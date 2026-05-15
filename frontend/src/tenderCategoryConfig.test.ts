import { describe, expect, it } from 'vitest';

import { categoryOptions, tenderCategoryDefinitions, uncategorizedCategory } from './tenderCategoryConfig';


describe('tenderCategoryConfig', () => {
  it('keeps category options aligned with definitions', () => {
    const labels = new Set(categoryOptions.map((item) => item.value));

    tenderCategoryDefinitions.forEach((definition) => {
      expect(labels.has(definition.title)).toBe(true);
    });
    expect(labels.has(uncategorizedCategory.title)).toBe(true);
  });

  it('keeps high-signal primary filters for common business modules', () => {
    expect(tenderCategoryDefinitions.find((item) => item.key === 'content')?.primaryFilter).toBe('短视频');
    expect(tenderCategoryDefinitions.find((item) => item.key === 'brand')?.primaryFilter).toBe('品牌');
  });
});
