import { Injectable, inject, signal } from '@angular/core';
import { Subject } from 'rxjs';

import { ApiService, errorMessage } from './api.service';
import { Book } from './models';

/**
 * Runs offer searches in the background with limited parallelism, so that e.g. a scan with
 * 15 books doesn't fire 15 × (number of shops) requests at once.
 *
 * Components read `pending()` / `errors()` to show progress and subscribe to `updated$` to
 * receive the refreshed book (offer count, cheapest offers) when its search is done.
 */
@Injectable({ providedIn: 'root' })
export class OfferSearchQueue {
  private api = inject(ApiService);
  private readonly concurrency = 2;
  private queue: number[] = [];
  private running = 0;

  /** Book ids that are queued or currently being searched. */
  readonly pending = signal<ReadonlySet<number>>(new Set());
  /** Per book: shops that failed (or the request error), as readable text. */
  readonly errors = signal<Readonly<Record<number, string>>>({});
  /** Emits the refreshed book after each finished search. */
  readonly updated$ = new Subject<Book>();

  enqueue(ids: number[]): void {
    const fresh = ids.filter((id) => !this.pending().has(id));
    if (!fresh.length) return;
    this.queue.push(...fresh);
    this.pending.update((s) => new Set([...s, ...fresh]));
    this.setError(fresh, '');
    this.pump();
  }

  /** Forget a book (e.g. deleted before its search started). */
  cancel(id: number): void {
    this.queue = this.queue.filter((q) => q !== id);
    this.done(id);
  }

  private pump(): void {
    while (this.running < this.concurrency && this.queue.length) {
      const id = this.queue.shift()!;
      this.running++;
      this.api.searchOffers(id).subscribe({
        next: (r) => {
          const failed = Object.entries(r.errors).map(([site, msg]) => `${site}: ${msg}`);
          this.setError([id], failed.join('\n'));
          this.updated$.next(r.book);
        },
        error: (e) => this.setError([id], errorMessage(e)),
      }).add(() => {
        this.running--;
        this.done(id);
        this.pump();
      });
    }
  }

  private done(id: number): void {
    this.pending.update((s) => {
      const next = new Set(s);
      next.delete(id);
      return next;
    });
  }

  private setError(ids: number[], msg: string): void {
    this.errors.update((e) => {
      const next = { ...e };
      for (const id of ids) {
        if (msg) next[id] = msg;
        else delete next[id];
      }
      return next;
    });
  }
}
