"""Packaging and publication guards use isolated fixtures and controlled transport."""

from support.stages import TestStage

TEST_STAGE = TestStage.REGRESSION
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('bluehole_release',ROOT/'Scripts/release_adapter.py')
adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)


class ReleaseAdapterTests(unittest.TestCase):
    def test_allowlist_rejects_unexpected_runtime_member(self):
        original=adapter.git
        def git(*args):
            result=original(*args)
            return result+'\0integrations/unexpected.py' if args[0]=='ls-files' else result
        with patch.object(adapter,'git',side_effect=git),patch.object(Path,'is_file',return_value=True):
            with self.assertRaisesRegex(ValueError,'allowlist'):adapter.members()

    def test_alpha_tag_separates_addon_and_blender_versions(self):
        self.assertEqual(adapter.release_tag('6.9.21',2),'bluehole-v6.9.21-blender5.2.2-alpha.2')
        with self.assertRaises(ValueError):adapter.release_tag('5.2.2',0)

    def test_development_receipt_cannot_be_relabelled_or_upload_without_gates(self):
        source=dict(dirty=True)
        with patch.object(adapter,'source_identity',return_value=source):
            with self.assertRaisesRegex(ValueError,'committed'):adapter.prepare({'source':source},'fake')
        client=Mock();transport=adapter.ReleaseTransport(client)
        with self.assertRaises(ValueError):transport.publish_draft({'publishable':False},confirmed=True)
        client.assert_not_called();client.reconcile.assert_not_called()

    def test_tag_collision_and_failed_prerequisite_stop_before_packaging(self):
        source=dict(dirty=False,addon_version='6.9.21')
        with patch.object(adapter,'source_identity',return_value=source), patch.object(adapter.subprocess,'run',return_value=Mock(returncode=0)):
            with self.assertRaisesRegex(ValueError,'already exists'):
                adapter.prepare(dict(source=source),'bluehole-v6.9.21-blender5.2.2-alpha.1')
        with TemporaryDirectory() as directory, patch.object(adapter,'source_identity',return_value=source):
            output=Path(directory)/'candidate.zip'
            with self.assertRaisesRegex(ValueError,'Prerequisite evidence'):
                adapter.package(output,validation=dict(status='failed',source=source))
            self.assertFalse(output.exists())
        with self.assertRaisesRegex(ValueError,'explicit commonUtils'):
            adapter.check_shared(None)

    def test_hosted_source_and_artifact_guards_reject_without_transport(self):
        with TemporaryDirectory() as directory:
            candidate=self.candidate(Path(directory));client=Mock()
            with patch.object(adapter,'source_identity',return_value=candidate['source']):
                candidate['evidence']['hosted']['platforms'].pop('windows')
                with self.assertRaisesRegex(ValueError,'hosted acceptance'):
                    adapter.ReleaseTransport(client).publish_draft(candidate,confirmed=True)
            client.reconcile.assert_not_called();client.create_draft.assert_not_called()

    def candidate(self,root):
        import zipfile,hashlib
        source=dict(dirty=False,commit='a'*40,addon_version='6.9.21')
        artifact=root/'addon.zip'
        with zipfile.ZipFile(artifact,'w') as archive:
            archive.writestr('BlueHole/build-identity.json',json.dumps(dict(source=source)))
        from build_manager.reporting import write_junit
        from Scripts.validation import portable_case_ids
        digest=hashlib.sha256(artifact.read_bytes()).hexdigest()
        def evidence_row(suite, identities):
            path=root/(suite+'.xml')
            cases=[]
            for identity in identities:
                classname,_,name=identity.rpartition('.')
                cases.append(dict(classname=classname,name=name,status='passed',seconds=.01))
            write_junit(path,suite,cases)
            return dict(status='passed',source=source,report=str(path),expected_tests=identities,
                        tests_run=len(identities),failures=0,errors=0,skipped=0)
        portable=evidence_row('portable.contracts',portable_case_ids())
        shared=evidence_row('shared.copy',['Scripts.release_adapter.shared_copy.<locals>.SharedCopy.test_pinned_shared_copy'])
        native=evidence_row('blender.integration',['driver.NativeAcceptance.test_supported_runtime_and_install'])
        native.update(runtime='Blender 5.2.2',registration_tested=True,artifact_sha256=digest,
                      keymap_lifecycle_tested=True,update_rollback_tested=True)
        inspection=evidence_row('package.inspection',['driver.PackageInspection.test_exact_member_inventory_and_checksums'])
        inspection['artifact_sha256']=digest
        evidence=dict(native=native,inspection=inspection,portable=portable,
            hosted=dict(status='passed',source=source,platforms=dict(macos='passed',linux='passed',windows='passed'),run_id='7'))
        return dict(source=source,artifact=str(artifact),sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
            shared=shared,publishable=True,blocked_gates=[],evidence=evidence,repository='ispaure/BlueHole',tag='bluehole-v6.9.21-blender5.2.2-alpha.1')

    def test_controlled_retry_reconciles_without_duplicate_draft(self):
        with TemporaryDirectory() as directory:
            candidate=self.candidate(Path(directory))
            receipt=dict(tag='fixture',status='draft created')
            client=Mock();client.reconcile.return_value=receipt
            with patch.object(adapter,'source_identity',return_value=candidate['source']):
                self.assertEqual(adapter.ReleaseTransport(client).publish_draft(candidate,confirmed=True),receipt)
            client.create_draft.assert_not_called()

    def test_upload_accepted_before_connection_loss_reconciles_exact_existing_asset(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('github_alpha',ROOT/'Scripts/github_alpha.py')
        client_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(client_module)
        with TemporaryDirectory() as directory:
            candidate=self.candidate(Path(directory));state={'release':None,'posts':0,'uploads':0}
            def transport(method,path,body):
                if method=='GET':
                    if '/releases/tags/' in path and state['release']:return state['release']
                    raise RuntimeError('GitHub HTTP 404')
                if method=='POST':
                    state['posts']+=1
                    state['release']=dict(id=17,draft=True,prerelease=True,target_commitish=candidate['source']['commit'],assets=[],html_url='https://example.invalid/draft/17')
                    return state['release']
                if method=='UPLOAD':
                    state['uploads']+=1
                    state['release']['assets']=[dict(id=23,name='addon.zip',digest='sha256:'+candidate['sha256'])]
                    raise ConnectionError('synthetic accepted upload before connection loss')
                raise AssertionError('Unexpected provider operation')
            client=client_module.GitHubDraftClient(transport=transport)
            with patch.object(adapter,'source_identity',return_value=candidate['source']):
                with self.assertRaises(ConnectionError):adapter.ReleaseTransport(client).publish_draft(candidate,confirmed=True)
                receipt=adapter.ReleaseTransport(client).publish_draft(candidate,confirmed=True)
            self.assertEqual(receipt['asset_id'],23);self.assertEqual(state['posts'],1);self.assertEqual(state['uploads'],1)
