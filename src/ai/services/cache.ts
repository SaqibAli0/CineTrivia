/**
 * @deprecated Import from `@/lib/cache` instead.
 *
 * `ServerCache` and `ONE_HOUR` moved to `src/lib/cache.ts` because non-AI data
 * layers (`lib/tvmaze.ts`, `lib/tmdb-details.ts`, `lib/tmdb-tv.ts`) and the
 * search actions depend on them. This shim keeps the existing AI flows working
 * unchanged; it can be deleted together with `src/ai/` once the Python service
 * is live.
 */

export * from '@/lib/cache';
