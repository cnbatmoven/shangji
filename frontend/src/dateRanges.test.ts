import { describe, expect, it } from 'vitest';

import { todayCreatedAtRange } from './dateRanges';

describe('date range helpers', () => {
  it('uses the Shanghai calendar day for today-created tender filters', () => {
    expect(todayCreatedAtRange(new Date('2026-05-12T18:30:00.000Z'))).toEqual({
      created_from: '2026-05-12T16:00:00.000Z',
      created_to: '2026-05-13T16:00:00.000Z',
    });
  });
});
