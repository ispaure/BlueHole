"""Suite routing, JUnit, exact ZIP native isolation and release gate contracts."""

from support.stages import TestStage

TEST_STAGE = TestStage.REGRESSION
import hashlib
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import zipfile

from build_manager.reporting import write_junit
from build_manager.test_results import read_junit
from Scripts import manager_plans, validation, reviewed_release

ROOT = Path(__file__).resolve().parents[2]


class ManagerSuiteTests(unittest.TestCase):
    def test_suite_validation_and_focused_pattern_rejection(self):
        validation.suite_selection('blender.integration', 'Check', 'blender')
        for suite, operation, pattern in [('missing','Check',''), ('blender.integration','Package',''),
                                           ('portable.contracts','Check',''), ('blender.integration','Check','test_*.py'),
                                           ('','Check','test_release*.py'), ('','Package','test_*.py')]:
            with self.subTest(suite=suite, operation=operation, pattern=pattern), self.assertRaises(ValueError):
                validation.suite_selection(suite, operation, 'blender', pattern)

    def plan(self, operation, suite='', **values):
        source = dict(dirty=False, commit='a', addon_version='6.9.21')
        env = dict(BLUEHOLE_MANAGER_SOURCE=json.dumps(source))
        plan = manager_plans.make_plan(operation, 'blender', 'Local', dict(suite=suite, **values), source, env, {}, ())
        self.addCleanup(shutil.rmtree, plan.workspace, True)
        return plan

    def test_portable_tests_are_left_to_the_manager_test_route(self):
        descriptor = json.loads((ROOT / 'build-project.json').read_text())
        route = descriptor['test_route']
        self.assertEqual(route['operation'], 'Test')
        self.assertEqual(set(route['before']), set(descriptor['capabilities']['operations']) - {'Test'})
        self.assertEqual(route['environment'], {'BLUEHOLE_CHECKOUT': '{project}'})
        # The route's capture must cover the whole checkout: checks() requires a byte-identical copy.
        checkout = os.environ.get('BLUEHOLE_CHECKOUT') or ROOT  # The route runs this file from a captured copy.
        tracked = subprocess.check_output(['git', 'ls-files', '-c', '-o', '--exclude-standard'], cwd=checkout, text=True)
        self.assertEqual(sorted(route['source']), sorted({line.split('/')[0] for line in tracked.splitlines()}))
        for operation in ('Check', 'Package', 'Prepare GitHub release', 'Reviewed GitHub draft'):
            phases = self.plan(operation, release_tag='bluehole-v6.9.21-blender5.2.2-alpha.1').phases
            self.assertFalse({'test-structure', 'portable-contracts'} & {phase.id for phase in phases})

    def test_check_runs_shared_copy_then_native_in_its_own_workspace(self):
        native = self.plan('Check', 'blender.integration')
        self.assertEqual([phase.id for phase in native.phases], ['blender-integration'])
        self.assertEqual(native.phases[0].dependencies, ())
        self.assertIn('junit', native.phases[0].artifact_types.values())
        check = self.plan('Check')
        rows = {phase.id: phase for phase in check.phases}
        self.assertEqual(list(rows), ['shared-copy', 'blender-integration'])
        self.assertEqual(rows['shared-copy'].argv[2:4], ('Scripts.validation', 'shared'))
        self.assertEqual(rows['blender-integration'].dependencies, ('shared-copy',))
        workspace = Path(check.workspace)
        self.assertTrue(workspace.is_dir() and workspace.is_relative_to(ROOT / 'tmp/test-results/checks'))
        # Planning marks the run so retention also prunes the Manager's gate capture of a plan never run.
        self.assertTrue((workspace / '.manager-build-output').is_file())
        for phase in check.phases:
            for artifact in phase.artifacts:
                self.assertEqual(Path(artifact).parent, workspace)

    def test_release_identifier_is_suggested_without_creating_or_publishing_tags(self):
        with patch('Scripts.release_adapter.subprocess.check_output',return_value='bluehole-v6.9.21-blender5.2.2-alpha.3\n') as read:
            plan=self.plan('Prepare GitHub release','release.acceptance')
        self.assertEqual(plan.source['release_tag'],'bluehole-v6.9.21-blender5.2.2-alpha.4')
        self.assertEqual(read.call_args.args[0][:3],['git','tag','--list'])
        self.assertFalse(any(phase.effect in {'publish','upload','dispatch'} for phase in plan.phases))

    def test_reviewed_draft_depends_on_all_required_case_and_package_gates(self):
        plan = self.plan('Reviewed GitHub draft', 'release.acceptance', release_tag='bluehole-v6.9.21-blender5.2.2-alpha.1')
        rows = {phase.id: phase for phase in plan.phases}
        self.assertEqual(rows['shared-copy'].dependencies, ())
        self.assertEqual(rows['package'].dependencies, ('shared-copy',))
        # Package and acceptance read the portable report the Manager's test gate writes in the run folder.
        self.assertEqual(rows['package'].argv[rows['package'].argv.index('--checks') + 1], plan.workspace)
        self.assertEqual(rows['blender-integration'].dependencies, ('package-inspection',))
        self.assertIn('--receipt', rows['blender-integration'].argv)
        self.assertEqual(rows['release-acceptance'].dependencies, ('package-inspection','blender-integration'))
        self.assertEqual(rows['release-acceptance'].argv[rows['release-acceptance'].argv.index('--checks') + 1], plan.workspace)
        self.assertEqual(rows['release-review'].dependencies, ('release-acceptance',))
        self.assertEqual(rows['github-draft'].dependencies, ('release-review',))
        self.assertEqual(rows['github-draft'].effect, 'upload')
        self.assertEqual(plan.effect, 'build')

    def test_missing_and_wrong_supported_runtime_produce_failing_case_reports(self):
        with TemporaryDirectory() as directory:
            root = Path(directory);report = root / 'native.xml'
            with patch.dict(os.environ, {'BLUEHOLE_BLENDER':''}), patch.object(validation, 'source', return_value={}):
                result = validation.native_suite(report)
            self.assertEqual(result['status'], 'failed')
            self.assertIn('Configure BLUEHOLE_BLENDER', read_junit(report)[0]['message'])
            binary = root / 'blender';binary.touch()
            with patch.dict(os.environ, {'BLUEHOLE_BLENDER':str(binary)}), patch.object(validation, 'source', return_value={}), \
                    patch.object(validation.subprocess, 'check_output', return_value='Blender 5.2.20\n'), \
                    patch.object(validation.subprocess, 'run') as run:
                self.assertEqual(validation.native_suite(report)['status'], 'failed')
            run.assert_not_called()

    def fixture_package(self, root):
        source = dict(commit='fixed', dirty=False)
        payload = b'bl_info={}'
        identity = dict(source=source, members={'__init__.py':hashlib.sha256(payload).hexdigest()})
        artifact = root / 'BlueHole.zip'
        with zipfile.ZipFile(artifact, 'w') as archive:
            archive.writestr('BlueHole/__init__.py', payload)
            archive.writestr('BlueHole/build-identity.json', json.dumps(identity))
        receipt = root / 'BlueHole.json'
        receipt.write_text(json.dumps(dict(source=source, artifact=str(artifact), sha256=hashlib.sha256(artifact.read_bytes()).hexdigest())))
        return receipt, source

    def test_package_inventory_inspects_actual_members_and_rejects_changed_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory);receipt, source = self.fixture_package(root)
            with patch.object(validation, 'source', return_value=source), patch('Scripts.release_adapter.members', return_value=['__init__.py']):
                self.assertEqual(validation.package_suite(receipt, root/'inspection.xml')['status'], 'passed')
                (root / 'BlueHole.zip').write_bytes(b'changed')
                self.assertEqual(validation.package_suite(receipt, root/'inspection.xml')['status'], 'failed')

    def test_native_driver_uses_exact_package_after_version_check(self):
        with TemporaryDirectory() as directory:
            root = Path(directory);receipt, source = self.fixture_package(root)
            binary = root / 'blender';binary.touch()
            with patch.object(validation, 'source', return_value=source), patch('Scripts.release_adapter.members', return_value=['__init__.py']), \
                    patch.dict(os.environ, {'BLUEHOLE_BLENDER':str(binary)}), \
                    patch.object(validation.subprocess, 'check_output', return_value='Blender 5.2.2\n'), \
                    patch.object(validation.subprocess, 'run') as run:
                result = validation.native_suite(root/'native.xml', receipt)
            self.assertEqual(result['status'], 'passed')
            self.assertIn('--package', run.call_args.args[0])
            self.assertEqual(run.call_count, 3)
            self.assertTrue(result['keymap_lifecycle_tested'])
            self.assertTrue(result['update_rollback_tested'])
            self.assertEqual(result['artifact_sha256'], json.loads(receipt.read_text())['sha256'])

    def test_zip_fixture_extraction_rejects_traversal_and_links(self):
        spec = importlib.util.spec_from_file_location('isolated_blender_smoke', ROOT/'tests/blender/blender_addon_smoke.py')
        smoke = importlib.util.module_from_spec(spec);spec.loader.exec_module(smoke)
        with TemporaryDirectory() as directory:
            root = Path(directory);archive = root/'bad.zip'
            for name in ('../escape', 'BlueHole/../escape', '/BlueHole/escape', 'Elsewhere/file'):
                with zipfile.ZipFile(archive, 'w') as files:files.writestr(name,'bad')
                with self.assertRaises(ValueError):smoke.extract_package(archive, root/'fixture')
            with zipfile.ZipFile(archive, 'w') as files:
                entry = zipfile.ZipInfo('BlueHole/link');entry.external_attr = 0o120777 << 16
                files.writestr(entry,'outside')
            with self.assertRaises(ValueError):smoke.extract_package(archive, root/'fixture')

    def evidence(self, root, suite, names, source):
        path = root / (suite + '.xml')
        cases = []
        for identity in names:
            classname, _, name = identity.rpartition('.')
            cases.append(dict(classname=classname, name=name, status='passed', seconds=.01))
        write_junit(path, suite, cases)
        return dict(status='passed',source=source, report=str(path),expected_tests=names, tests_run=len(names), failures=0, errors=0, skipped=0)

    def test_release_acceptance_checks_full_inventory_skips_native_package_and_hosted_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory);source = dict(dirty=False,commit='fixed')
            checks = self.evidence(root,'portable.contracts',['test_a.Case.test_one'],source)
            shared = self.evidence(root,'shared.copy',['Scripts.release_adapter.shared_copy.<locals>.SharedCopy.test_pinned_shared_copy'],source)
            native = self.evidence(root,'blender.integration',['driver.NativeAcceptance.test_supported_runtime_and_install'],source)
            native.update(runtime='Blender 5.2.2',registration_tested=True,artifact_sha256='digest',
                          keymap_lifecycle_tested=True,update_rollback_tested=True)
            inspection = self.evidence(root,'package.inspection',['driver.PackageInspection.test_exact_member_inventory_and_checksums'],source)
            inspection['artifact_sha256'] = 'digest'
            receipt = dict(source=source,sha256='digest',shared=shared)
            hosted = dict(status='passed',source=source,platforms=dict(macos='passed',linux='passed',windows='passed'),run_id='fixture')
            with patch.object(validation,'source',return_value=source), patch.object(validation,'portable_case_ids',return_value=['test_a.Case.test_one']):
                self.assertEqual(validation.release_acceptance(checks,receipt,inspection,native,hosted)['status'],'passed')
                with self.assertRaisesRegex(ValueError,'hosted'):validation.release_acceptance(checks,receipt,inspection,native,None)
                native['artifact_sha256'] = 'different'
                with self.assertRaisesRegex(ValueError,'exact package'):validation.release_acceptance(checks,receipt,inspection,native,hosted)
                native['artifact_sha256'] = 'digest';checks['skipped'] = 1
                with self.assertRaisesRegex(ValueError,'skipped'):validation.release_acceptance(checks,receipt,inspection,native,hosted)
                checks['skipped'] = 0
                with self.assertRaisesRegex(ValueError,'shared.copy'):
                    validation.release_acceptance(checks,dict(receipt,shared=None),inspection,native,hosted)
                with patch.object(validation,'portable_case_ids',return_value=['test_a.Case.test_one','test_a.Case.test_two']):
                    with self.assertRaisesRegex(ValueError,'full-suite inventory'):
                        validation.release_acceptance(checks,receipt,inspection,native,hosted)

    def test_portable_evidence_is_found_in_the_test_route_report(self):
        with TemporaryDirectory() as directory:
            run = Path(directory)
            with self.assertRaisesRegex(ValueError, 'found 0'):
                validation.portable_evidence(run)
            report = run / 'test-route-abc/reports/portable.contracts.json'
            report.parent.mkdir(parents=True)
            report.write_text('{}')
            self.assertEqual(validation.portable_evidence(run), report)
            self.assertEqual(validation.portable_evidence(report), report)
            (run / 'test-route-def/reports').mkdir(parents=True)
            (run / 'test-route-def/reports/portable.contracts.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'found 2'):
                validation.portable_evidence(run)

    def test_real_bridge_forwards_selected_suite_without_dispatch(self):
        request = dict(schema=1, action='plan', values=dict(operation='Check', target='blender', backend='Local', suite='blender.integration'))
        result = subprocess.run([sys.executable, 'Scripts/manager_bridge.py'], cwd=ROOT, input=json.dumps(request), capture_output=True, text=True, timeout=30)
        branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=ROOT, text=True).strip()
        if branch != 'blender-5.2.2/alpha':
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('limited to the existing Blender 5.2.2 alpha branch', result.stderr)
            return
        self.assertEqual(result.returncode,0,result.stderr)
        plan = json.loads(result.stdout)['result']
        self.addCleanup(shutil.rmtree, plan['workspace'], True)
        self.assertEqual([phase['id'] for phase in plan['phases']], ['blender-integration'])
        self.assertEqual(plan['source']['test_suite'],'blender.integration')

    def test_unapproved_or_interrupted_draft_never_uses_a_provider(self):
        with TemporaryDirectory() as directory:
            root = Path(directory);artifact = root/'addon.zip';artifact.write_bytes(b'fixture')
            candidate = root/'candidate.json';candidate.write_text(json.dumps(dict(artifact=str(artifact),sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),tag='fixture')))
            client = Mock()
            with patch.dict(os.environ,{'BUILD_MANAGER_APPROVED_PLAN':'','BUILD_MANAGER_APPROVED_ARTIFACTS':'[]'}):
                with self.assertRaisesRegex(ValueError,'approval'):reviewed_release.publish(candidate,root/'receipt.json',client=client)
            client.assert_not_called()
            rows = [dict(original_path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for path in (artifact,candidate)]
            env = dict(BUILD_MANAGER_APPROVED_PLAN='fixture',BUILD_MANAGER_APPROVED_ARTIFACTS=json.dumps(rows))
            with patch.dict(os.environ,env), patch('Scripts.release_adapter.verify_candidate'), \
                    patch('Scripts.release_adapter.ReleaseTransport.publish_draft',side_effect=ConnectionError('accepted before connection loss')) as effect:
                with self.assertRaises(ConnectionError):reviewed_release.publish(candidate,root/'receipt.json',client=client)
                with self.assertRaisesRegex(ValueError,'Reconcile'):reviewed_release.publish(candidate,root/'receipt.json',client=client)
            self.assertEqual(effect.call_count,1)

    def test_downloaded_hosted_evidence_relocates_only_files_inside_artifact_directory(self):
        from Scripts.hosted_alpha import relocated_candidate
        with TemporaryDirectory() as directory:
            root=Path(directory)
            candidate={'artifact':'/previous-macos-runner/addon.zip','evidence':{}}
            for name in ('portable','inspection','native'):
                filename=name+'.xml';(root/filename).write_text('<testsuite/>')
                candidate['evidence'][name]={'report':'/previous-macos-runner/'+filename,'source':{'commit':'fixed'}}
            actual=relocated_candidate(candidate,root)
            for name in candidate['evidence']:
                self.assertEqual(actual['evidence'][name]['report'],str((root/(name+'.xml')).resolve()))
                self.assertEqual(actual['evidence'][name]['source'],{'commit':'fixed'})
            self.assertTrue(candidate['evidence']['native']['report'].startswith('/previous-macos-runner/'))
            (root/'native.xml').unlink()
            with self.assertRaisesRegex(ValueError,'missing or unsafe'):
                relocated_candidate(candidate,root)
            outside=root.parent/('outside-'+root.name+'.xml');outside.write_text('<testsuite/>')
            try:
                (root/'native.xml').symlink_to(outside)
                with self.assertRaisesRegex(ValueError,'missing or unsafe'):
                    relocated_candidate(candidate,root)
            finally:outside.unlink()
