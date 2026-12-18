import copy,json,tempfile,unittest
from pathlib import Path
import audio_quality as aq

class ComparisonTests(unittest.TestCase):
    def test_formatting_is_not_a_word_error(self):
        self.assertTrue(aq.compare('Aproximadamente, vinte metros.','APROXIMADAMENTE vinte metros!')['text_matches'])
        self.assertEqual(aq.tokens('237,8 metros'),['237,8','metros'])
    def test_missing_word_and_time_hint(self):
        r={'transcript':'antes de segui lo','token_times':[{'token':x,'start':i,'end':i+.5} for i,x in enumerate(['antes','de','segui','lo'])],'duration_seconds':4}
        result=aq.evaluate({'id':'x','file':'x.wav','expected':'antes de voltar a segui-lo','targets':['voltar']},r)
        self.assertFalse(result['targets'][0]['recognized']);self.assertEqual(result['comparison']['word_errors'],2)
        self.assertEqual([x['expected'] for x in result['comparison']['edits']],['voltar','a'])
        self.assertTrue(all('listen_start' in x for x in result['comparison']['edits']))
        self.assertFalse(result['listening_approved'])
    def test_direction_swap_and_repeated_word(self):
        r=aq.compare('Vire à esquerda.','Vire à direita direita.')
        self.assertEqual(r['word_errors'],2);self.assertAlmostEqual(r['wer'],2/3)
    def test_exact_transcription_is_not_listening_approval(self):
        r=aq.evaluate({'id':'x','file':'x.wav','expected':'voltar','human_assessment':'pronunciation_bad'},
                      {'transcript':'voltar','token_times':[],'duration_seconds':1})
        self.assertTrue(r['comparison']['text_matches']);self.assertFalse(r['automatic_release_approved'])
    def test_no_hidden_numeric_or_name_conversion(self):
        self.assertFalse(aq.compare('duzentos metros','200 metros')['text_matches'])
        self.assertFalse(aq.compare('Bloco M','Bloco eme')['text_matches'])
    def test_complete_omission_and_insertion(self):
        self.assertEqual(aq.compare('voltar','')['word_errors'],1)
        self.assertEqual(aq.compare('voltar','voltar voltar')['word_errors'],1)
        with self.assertRaises(ValueError):aq.compare('','algo')
    def test_html_embeds_audio_and_escapes_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);f=tmp/'x.wav';f.write_bytes(b'RIFF-test')
            row=aq.evaluate({'id':'x','file':str(f),'expected':'</script><img onerror=alert(1)>','label':'<script>evil</script>'},
                            {'transcript':'algo','token_times':[],'duration_seconds':1,'transcription_seconds':.1,'cache_hit':False})
            out=tmp/'report.html';aq.write_html(out,{'cases':[row]});content=out.read_text(encoding='utf-8')
            self.assertNotIn('<script>evil',content);self.assertIn('data:audio/wav;base64,',content)
            self.assertNotIn('<img onerror',content)
    def test_cache_reuses_transcription_without_model_and_rejects_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);audio=tmp/'x.wav';audio.write_bytes(b'test-audio')
            checker=aq.Checker.__new__(aq.Checker);checker.cache=tmp;checker.fingerprint='engine-fixture'
            audio_sha=aq.sha(audio.read_bytes());key=aq.sha(aq.canonical([audio_sha,checker.fingerprint]))
            payload={'audio_sha256':audio_sha,'engine_fingerprint':checker.fingerprint,'transcript':'voltar'}
            cache=tmp/(key+'.json');aq.save(cache,{'payload':payload,'payload_sha256':aq.sha(aq.canonical(payload))})
            self.assertTrue(checker.transcribe(audio)['cache_hit'])
            payload['transcript']='corrupted';aq.save(cache,{'payload':payload,'payload_sha256':'wrong'})
            with self.assertRaisesRegex(ValueError,'Cache de transcrição divergente'):checker.transcribe(audio)

if __name__=='__main__':unittest.main()
