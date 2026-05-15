import type { TenderQuery } from './types';

const shanghaiTimezone = 'Asia/Shanghai';
const shanghaiOffset = '+08:00';

export function todayCreatedAtRange(now = new Date()): Pick<TenderQuery, 'created_from' | 'created_to'> {
  const date = dateInTimezone(now, shanghaiTimezone);
  const start = new Date(`${date}T00:00:00${shanghaiOffset}`);
  const end = new Date(start.getTime() + 24 * 60 * 60 * 1000);
  return {
    created_from: start.toISOString(),
    created_to: end.toISOString(),
  };
}

function dateInTimezone(value: Date, timeZone: string) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(value);
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}
