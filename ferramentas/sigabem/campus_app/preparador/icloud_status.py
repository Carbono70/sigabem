"""Read-only Windows Cloud Files status; does not upload, pin or hydrate files."""
import argparse,ctypes as c,json,struct
from ctypes import wintypes as w
from pathlib import Path

def status(paths):
    kernel=c.WinDLL('kernel32',use_last_error=True);cloud=c.WinDLL('cldapi')
    kernel.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE];kernel.CreateFileW.restype=w.HANDLE
    kernel.CloseHandle.argtypes=[w.HANDLE]
    cloud.CfGetPlaceholderInfo.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)];cloud.CfGetPlaceholderInfo.restype=c.c_long
    rows=[]
    for path in paths:
        path=Path(path);row={'file':str(path),'bytes':path.stat().st_size}
        handle=kernel.CreateFileW(str(path),0x80,7,None,3,0x00200000,None)
        if handle==c.c_void_p(-1).value:row['open_error']=c.get_last_error();rows.append(row);continue
        try:
            buffer=c.create_string_buffer(4096);length=w.DWORD()
            result=cloud.CfGetPlaceholderInfo(handle,1,buffer,len(buffer),c.byref(length));row['hresult']=hex(result&0xffffffff)
            if result==0:row.update(in_sync=struct.unpack_from('<I',buffer.raw,36)[0],modified_bytes=struct.unpack_from('<q',buffer.raw,16)[0])
        finally:kernel.CloseHandle(handle)
        rows.append(row)
    return rows

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('paths',nargs='+',type=Path);args=parser.parse_args()
    print(json.dumps(status(args.paths),ensure_ascii=False,indent=2))
