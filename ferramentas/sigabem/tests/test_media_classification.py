import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from media_classification import expanded, mentions, audio_suggestions

class AudioClassificationTest(unittest.TestCase):
    def test_boundaries_and_plural_blocks(self):
        text=expanded('Estou entre os blocos P e O. Depois os blocos N e O.')
        for name in ('Bloco P','Bloco O','Bloco N'): self.assertTrue(mentions(name,text))
        self.assertFalse(mentions('Bloco A','Bloco AB'))
        self.assertFalse(mentions('RU','estrutura'))
    def test_explicit_name_is_pending_with_excerpt_and_no_automatic_links(self):
        options={'locality_ids':[{'id':'p','name':'Bloco P'}],'area_ids':[],'partition_ids':[]}
        state={'entities':[{'id':'p','kind':'source','deleted':False,'data':{'name':'Bloco P','representation_ids':[]}}]}
        text='Dando a volta no bloco P';data={'transcript':text,'transcription':{'transcript':text,'segments':[{'text':text,'start':3}]}}
        result=audio_suggestions(data,state,options)
        self.assertEqual(result[0]['start_s'],3);self.assertEqual(result[0]['review_status'],'pending');self.assertIn('bloco P',result[0]['quote'])
        self.assertNotIn('locality_ids',data)

if __name__=='__main__':unittest.main()
