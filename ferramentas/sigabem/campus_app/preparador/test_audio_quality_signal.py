import unittest
import numpy as np
import audio_quality_signal as signal
from audio_quality import tokens

class SignalTests(unittest.TestCase):
    def fixture(self):
        rate=16000;t=np.arange(rate*.9)/rate
        spoken=(np.sin(2*np.pi*(160*t+90*t*t))+.3*np.sin(2*np.pi*1100*t))*np.sin(np.pi*t/.9)**2*.1
        return np.concatenate([np.zeros(1600),spoken,np.zeros(6400),spoken*.7,np.zeros(3200)]).astype('float32')
    def record(self):
        samples=self.fixture();acoustics=signal.analyze(samples)
        self.assertTrue(acoustics['possible_repetitions'])
        return {'duration_seconds':len(samples)/16000,'acoustics':acoustics,'words':[{'start':.1,'end':1}]}
    def test_independent_signal_finds_untranscribed_repetition(self):
        record=self.record();windows=[]
        def transcribe(a,b):windows.append((a,b));return {'transcript':'Bom dia.','cache_hit':False}
        check=signal.assess('Bom dia.',record,transcribe,tokens)
        self.assertIn('unexpected_repetition',[x['code'] for x in check['alerts']])
        self.assertIn('speech_not_transcribed',[x['code'] for x in check['alerts']])
        self.assertGreaterEqual(len(windows),2)
    def test_intended_repetition_is_not_an_unexpected_audio_repeat(self):
        record=self.record();check=signal.assess('Bom dia. Bom dia.',record,lambda a,b:{'transcript':'Bom dia.','cache_hit':True},tokens)
        self.assertNotIn('unexpected_repetition',[x['code'] for x in check['alerts']])
        self.assertTrue(check['repetitions'][0]['expected_repetition'])
        self.assertEqual(check['repetitions'][0]['expected_occurrences'],2)
        self.assertIn('expected_repetition_not_transcribed',[x['code'] for x in check['alerts']])
    def test_similarity_alone_does_not_claim_extra_repetition(self):
        record=self.record();answers=iter(['Bom dia.','Outro texto.','Bom dia.'])
        check=signal.assess('Bom dia.',record,lambda a,b:{'transcript':next(answers),'cache_hit':False},tokens)
        self.assertFalse(check['repetitions'][0]['independently_matched'])
        self.assertNotIn('unexpected_repetition',[x['code'] for x in check['alerts']])
    def test_silence_is_not_repetition_and_full_coverage_is_not_missing(self):
        self.assertEqual(signal.analyze(np.zeros(16000))['possible_repetitions'],[])
        self.assertEqual(signal.uncovered({'speech_intervals':[{'start':0,'end':2}]},[{'start':0,'end':2}]),[])
    def test_comparison_counts_legitimate_occurrences(self):
        self.assertEqual(signal.occurrences(tokens('olá bom dia olá bom dia'),tokens('olá bom dia')),2)

if __name__=='__main__':unittest.main()
