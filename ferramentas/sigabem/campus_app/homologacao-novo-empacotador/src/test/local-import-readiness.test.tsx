import type { ReactNode } from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { Route } from '../routes/mapas.carregar';
import { LIMITS } from '../lib/package/importer';

const mocks = vi.hoisted(() => ({ app: vi.fn(), importFile: vi.fn() }));
vi.mock('@/lib/app-state', () => ({ useApp: mocks.app }));
vi.mock('@tanstack/react-router', async original => ({
  ...await original<typeof import('@tanstack/react-router')>(),
  Link: ({ children, to }: { children: ReactNode; to: string }) => <a href={to}>{children}</a>,
}));

afterEach(() => { cleanup(); vi.clearAllMocks(); });

function component() {
  const Component = Route.options.component;
  if (!Component) throw new Error('Missing local import component');
  return Component;
}

it('blocks file selection until local storage is ready, then imports normally', async () => {
  mocks.importFile.mockResolvedValue(null);
  mocks.app.mockReturnValue({ ready: false, storageReady: false, packageError: '', importFile: mocks.importFile });
  const Component = component();
  const { rerender } = render(<Component />);
  const input = screen.getByLabelText('Arquivo do mapa');

  expect(screen.getByRole('button', { name: 'Escolher arquivo local' })).toBeDisabled();
  expect(input).toBeDisabled();
  expect(screen.getByRole('status')).toHaveTextContent('Preparando armazenamento local…');
  fireEvent.change(input, { target: { files: [new File(['mapa'], 'mapa.zip', { type: 'application/zip' })] } });
  expect(mocks.importFile).not.toHaveBeenCalled();

  mocks.app.mockReturnValue({ ready: true, storageReady: true, packageError: '', importFile: mocks.importFile });
  rerender(<Component />);
  expect(screen.getByLabelText('Escolher arquivo local')).toBeInTheDocument();
  expect(input).toBeEnabled();
  expect(screen.queryByText('Preparando armazenamento local…')).not.toBeInTheDocument();

  const file = new File(['mapa'], 'mapa.zip', { type: 'application/zip' });
  fireEvent.change(input, { target: { files: [file] } });
  await waitFor(() => expect(mocks.importFile).toHaveBeenCalledOnce());
  expect(mocks.importFile).toHaveBeenCalledWith(file);
  expect(await screen.findByText('Troca cancelada. Mapa e trajeto mantidos.')).toBeInTheDocument();
});

it('keeps initialization failure visible and selection disabled when ready has no store', () => {
  const packageError = 'Armazenamento local indisponível. Tente reabrir o aplicativo.';
  mocks.app.mockReturnValue({ ready: true, storageReady: false, packageError, importFile: mocks.importFile });
  const Component = component();
  render(<Component />);
  const input = screen.getByLabelText('Arquivo do mapa');

  expect(screen.getByRole('alert')).toHaveTextContent(packageError);
  expect(screen.getByRole('button', { name: 'Escolher arquivo local' })).toBeDisabled();
  expect(input).toBeDisabled();
  expect(screen.queryByText('Preparando armazenamento local…')).not.toBeInTheDocument();
  fireEvent.change(input, { target: { files: [new File(['mapa'], 'mapa.zip')] } });
  expect(mocks.importFile).not.toHaveBeenCalled();
});

it('allows replacement when storage exists but the saved map has an error', async () => {
  const packageError = 'Não foi possível reabrir o mapa guardado.';
  mocks.importFile.mockResolvedValue(null);
  mocks.app.mockReturnValue({ ready: true, storageReady: true, packageError, importFile: mocks.importFile });
  const Component = component();
  render(<Component />);
  const input = screen.getByLabelText('Arquivo do mapa');

  expect(screen.getByRole('alert')).toHaveTextContent(packageError);
  expect(input).toBeEnabled();
  const file = new File(['mapa'], 'substituto.zip', { type: 'application/zip' });
  fireEvent.change(input, { target: { files: [file] } });
  await waitFor(() => expect(mocks.importFile).toHaveBeenCalledWith(file));
});

it('rejects an oversize local file before calling the provider or reading its buffer', async () => {
  mocks.app.mockReturnValue({ ready: true, storageReady: true, packageError: '', importFile: mocks.importFile });
  const Component = component();
  render(<Component />);
  const file = new File(['small'], 'grande.zip');
  Object.defineProperty(file, 'size', { value: LIMITS.maxCompressedBytes + 1 });
  const read = vi.fn();
  Object.defineProperty(file, 'arrayBuffer', { value: read });
  fireEvent.change(screen.getByLabelText('Arquivo do mapa'), { target: { files: [file] } });
  expect(await screen.findByRole('alert')).toHaveTextContent('Arquivo acima de 256 MiB.');
  expect(mocks.importFile).not.toHaveBeenCalled();
  expect(read).not.toHaveBeenCalled();
});

