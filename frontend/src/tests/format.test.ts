import { AxiosError, AxiosHeaders } from 'axios';
import { describe, expect, it } from 'vitest';
import { extractErrorMessage } from '../lib/errors';
import {
  formatBytes,
  formatDuration,
  formatEnumLabel,
  formatPercent,
  getInitials,
} from '../lib/format';

describe('format helpers', () => {
  it('formats byte sizes accurately', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2.0 KB');
    expect(formatBytes(5 * 1024 * 1024)).toBe('5.0 MB');
    expect(formatBytes(null)).toBe('—');
  });

  it('formats durations into minutes and seconds', () => {
    expect(formatDuration(45)).toBe('45s');
    expect(formatDuration(125)).toBe('2m 5s');
    expect(formatDuration(undefined)).toBe('—');
  });

  it('formats enum labels, percentages, and initials', () => {
    expect(formatEnumLabel('MISSING_HELMET')).toBe('Missing Helmet');
    expect(formatPercent(0.873)).toBe('87%');
    expect(getInitials('Jordan Patel')).toBe('JP');
    expect(getInitials('Admin')).toBe('AD');
    expect(getInitials('')).toBe('SS');
  });
});

describe('extractErrorMessage', () => {
  it('extracts backend error envelopes and validation details', () => {
    const err = new AxiosError('Bad Request', '400', undefined, undefined, {
      status: 422,
      statusText: 'Unprocessable Content',
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: {
        error: {
          code: 'VALIDATION_ERROR',
          message: 'Request validation failed.',
          detail: [{ loc: ['body', 'email'], msg: 'Invalid email address' }],
        },
      },
    });
    expect(extractErrorMessage(err)).toBe('email: Invalid email address');
  });

  it('handles network errors clearly', () => {
    const err = new AxiosError('Network Error', 'ERR_NETWORK');
    expect(extractErrorMessage(err)).toContain('FastAPI is running');
  });
});
