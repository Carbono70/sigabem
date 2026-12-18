import importlib.util,io,json,math,sys,unittest
from pathlib import Path

BASE=Path(__file__).resolve().parent
module_path=Path(sys.argv.pop(1)) if len(sys.argv)>1 and sys.argv[1].endswith('.py') else BASE.parent/'json_stream.py'
spec=importlib.util.spec_from_file_location('streaming_json_under_test',module_path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class BoundedStream(io.StringIO):
    def read(self,size=-1):
        if size<0:raise AssertionError('Unbounded read')
        return super().read(size)

class StreamingJson(unittest.TestCase):
    def test_nested_unicode_escapes_and_numeric_boundaries(self):
        value={'chave 🧭':['ação','a"b\\c\n',-124,1.234e-17,True,False,None,{},[],{'x':[0,4]}],'long':'á🧭'*5000}
        for ascii_only in [False,True]:
            text=json.dumps(value,ensure_ascii=ascii_only,indent=2)
            for size in [1,7,31,4096]:
                with self.subTest(ascii_only=ascii_only,size=size):
                    self.assertEqual(module.load(BoundedStream(text),chunk_size=size),value)

    def test_scalar_values_and_whitespace(self):
        for text in [' 12.34e-5 \n','-123456789','true','null','false','"x"','[]','{}','[1,2,3]','{"x":1,"x":2}','-0.0']:
            for size in [1,2,19]:
                self.assertEqual(module.load(BoundedStream(text),chunk_size=size),json.loads(text))

    def test_malformed_documents_stay_rejected(self):
        for text in ['', '[', '{', '[1,]', '{"a":1,}', '{"a" 1}', 'truex','1e','1.','01','[true false]','{} {}','"bad\\q"','"unterminated']:
            for size in [1,7,1024]:
                with self.subTest(text=text,size=size):
                    with self.assertRaises(json.JSONDecodeError):module.load(BoundedStream(text),chunk_size=size)

    def test_large_record_uses_bounded_reads_and_matches_reference(self):
        value={'routes':[{'id':i,'text':'🧭 Siga até a bifurcação.','numbers':[1,2,3]} for i in range(10000)]}
        text=json.dumps(value,ensure_ascii=False)
        self.assertEqual(module.load(BoundedStream(text),chunk_size=16384),value)

    def test_stdlib_constants_and_invalid_chunk_size(self):
        self.assertTrue(math.isnan(module.load(BoundedStream('NaN'),chunk_size=1)))
        self.assertEqual(module.load(BoundedStream('Infinity'),chunk_size=1),math.inf)
        for size in [0,-1,True,1.5]:
            with self.assertRaises(ValueError):module.load(io.StringIO('{}'),chunk_size=size)

if __name__=='__main__':unittest.main()
