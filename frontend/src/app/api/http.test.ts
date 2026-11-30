import { describe, expect, it, vi } from 'vitest';
import { ApiError, get, put, query } from './http';
import { mockApi } from '@/test/utils';

describe('http client', () => {
  it('prefixes every path with /api and parses JSON', async () => {
    const fetchMock = mockApi({ 'GET /api/trading/orders': { body: [{ id: '1' }] } });
    await expect(get('/trading/orders')).resolves.toEqual([{ id: '1' }]);
    expect(fetchMock).toHaveBeenCalledWith('/api/trading/orders', expect.anything());
  });

  it('sends JSON bodies with a content type', async () => {
    const fetchMock = mockApi({
      'PUT /api/trading/risk-rules': (init) => ({ body: JSON.parse(String(init?.body)) }),
    });
    await expect(put('/trading/risk-rules', { a: 1 })).resolves.toEqual({ a: 1 });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json');
  });

  it('throws ApiError with the FastAPI detail message', async () => {
    mockApi({ 'GET /api/x': { status: 422, body: { detail: [{ msg: 'bad value' }] } } });
    await expect(get('/x')).rejects.toMatchObject({ status: 422, message: 'bad value' });
  });

  it('throws ApiError with status 0 when the network fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')));
    const err = await get<never>('/x').catch((e: ApiError) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
  });

  it('builds query strings and skips empty values', () => {
    expect(query({ status: 'FILLED', symbol: undefined, limit: 10 })).toBe(
      '?status=FILLED&limit=10',
    );
    expect(query({ status: '' })).toBe('');
  });
});
