import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { LocalMapImage } from '../components/map-media';
import type { StoredMedia } from '../lib/package/map-media';
const media=(alt:string):StoredMedia=>({bytes:new Uint8Array([1]),descriptor:{path:'assets/map-icon.png',mime_type:'image/png',bytes:1,sha256:'a'.repeat(64),width:512,height:512,alt}});
beforeEach(()=>{let n=0;vi.stubGlobal('URL',class extends URL {static override createObjectURL=vi.fn(()=>`blob:local-${++n}`);static override revokeObjectURL=vi.fn();});});
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
it('decode error removes the broken icon, uses local fallback without retry and resets for another asset',()=>{
 const a=media('A'),b=media('B');const view=render(<LocalMapImage media={a} kind="icon"/>);
 fireEvent.error(screen.getByRole('img',{name:'A'}));expect(screen.queryByRole('img')).toBeNull();expect(view.container.querySelector('svg')).not.toBeNull();expect(screen.getByRole('status')).toBeVisible();
 view.rerender(<LocalMapImage media={a} kind="icon"/>);expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
 view.rerender(<LocalMapImage media={b} kind="icon"/>);expect(screen.getByRole('img',{name:'B'})).toHaveAttribute('src','blob:local-2');expect(screen.queryByRole('status')).toBeNull();expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:local-1');
});
it('failed photo is omitted, no generic photo or external URL request',()=>{
 const view=render(<LocalMapImage media={media('Foto')} kind="photo"/>);expect(screen.getByRole('img')).toHaveAttribute('src','blob:local-1');fireEvent.error(screen.getByRole('img'));expect(screen.queryByRole('img')).toBeNull();expect(view.container.querySelector('svg')).toBeNull();expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
});
