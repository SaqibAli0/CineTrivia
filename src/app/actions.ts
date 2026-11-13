'use server';

import { recommendMovie } from '@/ai/flows/movie-recommendation';
import { movieFunFact } from '@/ai/flows/movie-fun-fact';
import { generateMoviePoster } from '@/ai/flows/generate-movie-poster';
import {
  type RecommendMovieInput,
  type RecommendMovieOutput,
  type MovieFunFactInput,
  type GenerateMoviePosterInput,
} from '@/ai/types';
import { recommendationCache } from '@/ai/services/recommendation-cache';
import { AI_ROUTES, AiServiceError, callAiService, isPythonAiEnabled } from '@/lib/ai-client';
import { withRetry } from '@/lib/retry';

const MAX_INPUT_LENGTH = 200;

const rateLimiter = {
  requests: new Map<string, number[]>(),

  check(action: string, maxPerMinute: number = 10): boolean {
    const now = Date.now();
    const windowMs = 60_000;
    const timestamps = this.requests.get(action) || [];
    const recent = timestamps.filter((t) => now - t < windowMs);
    this.requests.set(action, recent);

    if (recent.length >= maxPerMinute) return false;
    recent.push(now);
    return true;
  },
};

function validateInput(text: string): string {
  const trimmed = text.trim();
  if (trimmed.length > MAX_INPUT_LENGTH) {
    throw new Error(`Input too long. Maximum ${MAX_INPUT_LENGTH} characters.`);
  }
  return trimmed;
}

/**
 * Wrap errors into short, user-friendly messages.
 * Logs the full error server-side for debugging.
 */
function friendlyError(error: unknown, fallbackMessage: string): Error {
  const raw = error instanceof Error ? error.message : String(error);
  console.error('[Action Error]', raw);

  // The Python AI service is a single hop: report it as such instead of
  // guessing from status numbers below.
  if (error instanceof AiServiceError) {
    if (error.status === 429) {
      return new Error('Too many requests. Please wait a moment and try again.');
    }
    if (error.code === 'INVALID_INPUT') {
      return new Error('That request could not be processed. Please rephrase and try again.');
    }
    return new Error('AI service is temporarily unavailable.');
  }

  if (raw.includes('503') || raw.includes('Service Unavailable')) {
    return new Error('Our service is temporarily busy. Please try again in a moment.');
  }
  if (raw.includes('429') || raw.includes('rate') || raw.includes('quota')) {
    return new Error('Too many requests. Please wait a moment and try again.');
  }
  if (raw.includes('401') || raw.includes('API key')) {
    return new Error('Service configuration error. Please contact support.');
  }
  if (raw.includes('TMDB') || raw.includes('TMDB_API_KEY')) {
    return new Error('Movie database is temporarily unavailable.');
  }
  if (raw.includes('TVmaze')) {
    return new Error('TV database is temporarily unavailable.');
  }

  return new Error(fallbackMessage);
}

export async function getMovieRecommendation(input: RecommendMovieInput): Promise<RecommendMovieOutput> {
  if (!rateLimiter.check('recommendation', 10)) {
    throw new Error('Too many requests. Please wait a moment.');
  }

  try {
    const moodOrGenre = validateInput(input.moodOrGenre);
    if (isPythonAiEnabled()) {
      // The exclude list is owned here (never stored by the AI service): send
      // the recent picks, then remember the new one for the next call.
      const result = await callAiService<RecommendMovieOutput>({
        path: AI_ROUTES.recommendation,
        body: {
          moodOrGenre,
          mediaType: input.mediaType,
          excludeList: recommendationCache.getRecentMovies(),
        },
      });
      recommendationCache.add(result.title, result.year);
      return result;
    }
    return await withRetry(() => recommendMovie({ moodOrGenre, mediaType: input.mediaType }));
  } catch (error) {
    throw friendlyError(error, 'Could not get a recommendation right now. Please try again.');
  }
}

export async function getMovieFunFact(input: MovieFunFactInput) {
  if (!rateLimiter.check('funFact', 15)) {
    throw new Error('Too many requests. Please wait a moment.');
  }

  try {
    const movieTitle = validateInput(input.movieTitle);
    if (isPythonAiEnabled()) {
      return await callAiService<{ funFact: string }>({
        path: AI_ROUTES.funFact,
        body: {
          movieTitle,
          skipCache: input.skipCache,
          mediaType: input.mediaType,
        },
      });
    }
    return await withRetry(() => movieFunFact({ movieTitle, skipCache: input.skipCache, mediaType: input.mediaType }));
  } catch (error) {
    throw friendlyError(error, 'Could not fetch a fun fact right now. Please try again.');
  }
}

export async function getMoviePoster(input: GenerateMoviePosterInput) {
  if (!rateLimiter.check('poster', 20)) {
    throw new Error('Too many requests. Please wait a moment.');
  }

  try {
    const title = validateInput(input.title);
    if (isPythonAiEnabled()) {
      return await callAiService<{ posterDataUri: string }>({
        path: AI_ROUTES.poster,
        body: { title, description: input.description, genre: input.genre },
      });
    }
    return await withRetry(() => generateMoviePoster({
      title,
      description: input.description,
      genre: input.genre,
    }), { maxAttempts: 2 });
  } catch (error) {
    throw friendlyError(error, 'Could not load poster.');
  }
}
