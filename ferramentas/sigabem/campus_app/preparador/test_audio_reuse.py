import copy,io,tempfile,unittest,wave
from pathlib import Path
from unittest.mock import patch
import audio_reuse as reuse,core,mp3_distribution as mp
from test_interconnection import project
from test_project_workflow import MODEL

class AudioReuseTests(unittest.TestCase):
    def fixture(self):
        p=project();p['audio_reuse']=reuse.MODE
        for i,s in enumerate(p['source']['snapshot']['segments'],1):s['number']=i
        p['source']['snapshot']['project_id']='synthetic'
        r=core.add_route(p,'a','c',['ab','bc'],'Synthetic')
        r['overview']='First sentence. \tSecond sentence.\r\nFirst sentence.'
        r['farewell']='Second sentence.'
        r['sections']=[{'id':'section-one','title':'Synthetic','text':'First sentence.','segment_ids':['ab','bc'],'reviewed':False}]
        r['instructions']={sid:{'text':'First sentence.','reviewed':False,'confirmable':sid=='bc'} for sid in r['segment_ids']};r['ready']=True
        plan=reuse.plan(p,MODEL);p['audio_clips']={}
        stream=io.BytesIO()
        with wave.open(stream,'wb') as wav:wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(44100);wav.writeframes(b'\0\0'*4410)
        raw=stream.getvalue()
        for key,spec in plan['clips'].items():p['audio_clips'][key]={'key':key,'spec':spec,'sha256':core.digest(raw),'duration_seconds':.1,'reviewed':False}
        p['audio']={tid:reuse.logical_record(ref,p['audio_clips']) for tid,ref in plan['references'].items()}
        return p,r,raw
    def test_exact_whitespace_decimals_and_repetition(self):
        text='Value 12.3. \tNext!\r\nNext!'
        pieces=reuse.split(text)
        self.assertEqual([x['text'] for x in pieces],['Value 12.3.','Next!','Next!'])
        self.assertEqual(''.join(x['text']+x['separator_after'] for x in pieces),text)
    def test_manifest_reuses_two_files_and_preserves_all_references(self):
        p,r,raw=self.fixture();m=core.make_manifest(p,MODEL)
        self.assertEqual(len(m['audio']),2)
        self.assertEqual(m['compatibility']['min_app_version'],'0.17.1')
        self.assertIn(reuse.CONTRACT,m['compatibility']['required_features'])
        clips={x['id']:x for x in m['audio']};entries={x['id']:x for x in m['audio_playlists']['entries']}
        for e in entries.values():
            self.assertEqual(''.join(clips[x['audio_id']]['text']+x['separator_after'] for x in e['parts']),e['text'])
            self.assertEqual(core.digest(e['text'].encode()),e['text_hash'])
            self.assertAlmostEqual(e['duration_seconds'],len(e['parts'])*.1)
        self.assertEqual(m['sections'][0]['audio_id'],m['instructions'][0]['audio_id'])
        self.assertFalse(any(x['eligible'] for x in m['routes']))
    def test_validates_physical_hash_duration_and_no_review_transfer(self):
        p,r,raw=self.fixture();record=p['audio'][r['id']+'-overview']
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            for key in p['audio_clips']:(directory/(key+'.wav')).write_bytes(raw)
            reuse.validate_record(p,record,r['overview'],directory,MODEL)
            preview=reuse.preview_wav(p,record,directory)
            with wave.open(io.BytesIO(preview),'rb') as wav:self.assertEqual(wav.getnframes(),4410*3)
            self.assertFalse(record['reviewed'])
            next(directory.glob('*.wav')).write_bytes(b'corrupt')
            with self.assertRaises(ValueError):reuse.validate_record(p,record,r['overview'],directory,MODEL)
    def test_component_reuse_carries_verified_clips_without_listening_approval(self):
        import preparation_workspace as library
        p,r,raw=self.fixture()
        for a in p['audio'].values():a['reviewed']=True
        target=copy.deepcopy(p);target['audio']={};target['audio_clips']={}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);directory=root/'audio';directory.mkdir()
            for key in p['audio_clips']:(directory/(key+'.wav')).write_bytes(raw)
            with patch('voice.model_info',return_value=MODEL):result=library.apply_components(target,p,['audio'],root)
            self.assertEqual(len(result['audio']),len(p['audio']))
            self.assertEqual(set(result['audio_clips']),set(p['audio_clips']))
            self.assertTrue(all(a['reviewed'] is False for a in result['audio'].values()))
            self.assertEqual(target['audio'],{})
            for file in directory.glob('*.wav'):file.write_bytes(b'corrupt')
            with patch('voice.model_info',return_value=MODEL):result=library.apply_components(target,p,['audio'],root)
            self.assertEqual(result['audio'],{})
    def test_rejects_separator_text_and_metadata_tampering(self):
        p,r,raw=self.fixture();record=p['audio'][r['id']+'-overview']
        for field,value in [('sha256','bad'),('duration_seconds',999)]:
            changed=copy.deepcopy(record);changed[field]=value
            with self.assertRaises(ValueError):reuse.validate_record(p,changed,r['overview'],model=MODEL)
        changed=copy.deepcopy(record);changed['parts'][0]['separator_after']=' '
        with self.assertRaises(ValueError):reuse.validate_record(p,changed,r['overview'],model=MODEL)
        changed=copy.deepcopy(p);next(iter(changed['audio_clips'].values()))['spec']['speed']=1.3
        with self.assertRaises(ValueError):reuse.validate_record(changed,record,r['overview'],model=MODEL)
    def test_a2_a3_profiles_do_not_modify_rhythm(self):
        self.assertEqual(mp.A2_PROFILE['bitrate_kbps'],32);self.assertEqual(mp.A3_PROFILE['bitrate_kbps'],48)
        self.assertEqual(mp.A2_PROFILE['sample_rate'],44100);self.assertEqual(mp.A3_PROFILE['sample_rate'],44100)
        self.assertNotIn('speed',mp.A3_PROFILE)
    def test_explicit_trial_release_does_not_weaken_normal_listening_gate(self):
        import visual_workflow as wf
        from test_project_workflow import project as structured_project,through_scripts
        p=structured_project();p['audio_reuse']=reuse.MODE;through_scripts(p)
        plan=reuse.plan(p,MODEL);p['audio_clips']={}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);directory=root/'audio';directory.mkdir()
            stream=io.BytesIO()
            with wave.open(stream,'wb') as wav:wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(44100);wav.writeframes(b'\0\0'*4410)
            raw=stream.getvalue()
            for key,spec in plan['clips'].items():
                (directory/(key+'.wav')).write_bytes(raw)
                p['audio_clips'][key]={'key':key,'spec':spec,'sha256':core.digest(raw),'duration_seconds':.1,'reviewed':False}
            p['audio']={aid:reuse.logical_record(ref,p['audio_clips']) for aid,ref in plan['references'].items()}
            wf.approve(p,'audio','Synthetic',root=root,model=MODEL,without_review=True)
            with self.assertRaises(ValueError):wf.approve(p,'release','Synthetic',root=root,model=MODEL)
            with self.assertRaises(ValueError):wf.approve_interface_release(p,'Synthetic',root,MODEL,{})
            authorization={'scope':'interface_test_without_listening','interface_test_only':True,'authorized_at':'synthetic','user_statement':'Synthetic test authorization'}
            report=wf.approve_interface_release(p,'Synthetic',root,MODEL,authorization)
            self.assertFalse(report['errors'])
            manifest=core.make_manifest(p,MODEL)
            self.assertEqual(manifest['publication_status'],'interface_test')
            self.assertTrue(all(r['eligible'] is False and r['status']=='draft' for r in manifest['routes']))
            self.assertTrue(all(a['reviewed'] is False for a in p['audio'].values()))
