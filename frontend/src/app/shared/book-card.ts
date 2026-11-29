import { CurrencyPipe, PercentPipe } from '@angular/common';
import { Component, computed, inject, input, output, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiService, errorMessage } from '../core/api.service';
import { Book, BookInput } from '../core/models';
import { OfferSearchQueue } from '../core/offer-search-queue.service';
import { BookForm } from './book-form';

/** One cell of the book grid: shows a scanned/entered book and lets the user edit, confirm,
 *  delete it or search shops for offers. */
@Component({
  selector: 'app-book-card',
  imports: [BookForm, RouterLink, PercentPipe, CurrencyPipe],
  host: { class: 'col' },
  template: `
    @let b = book();
    <div class="card h-100 book-cell" [class.discovered]="b.status === 'discovered'" [class.highlight]="highlight()"
         (mouseenter)="hovered.emit(b.id)" (mouseleave)="hovered.emit(null)">
      @if (editing()) {
        <div class="card-body">
          <app-book-form [value]="b" [busy]="busy()" [error]="error()"
                         [submitLabel]="b.status === 'discovered' ? 'Save to library' : 'Save'"
                         (submitted)="save($event)" (cancelled)="editing.set(false); error.set('')" />
        </div>
      } @else {
        <div class="card-body d-flex gap-3">
          @if (b.cover_url && !coverFailed()) {
            <img class="cover" [src]="b.cover_url" alt="" loading="lazy" (error)="coverFailed.set(true)" />
          } @else {
            <div class="cover cover-placeholder"><i class="bi bi-book"></i></div>
          }
          <div class="flex-grow-1 min-w-0">
            <div class="d-flex flex-wrap gap-1 mb-1">
              @if (b.status === 'discovered') {
                <span class="badge text-bg-warning">Discovered</span>
              } @else {
                <span class="badge text-bg-success">Saved</span>
              }
              <span class="badge text-bg-light border">
                <i class="bi" [class.bi-camera]="b.source === 'scan'" [class.bi-pencil]="b.source === 'manual'"></i>
                {{ b.source === 'scan' ? 'Scan' : 'Manual' }}
              </span>
              @if (b.confidence !== null) {
                <span class="badge border" [class]="confidenceClass(b.confidence)"
                      title="How sure the model is about this detection">{{ b.confidence | percent }}</span>
              }
            </div>
            <h6 class="title mb-1" [title]="b.title">{{ b.title }}</h6>
            <div class="text-body-secondary small text-truncate">{{ b.author || 'Unknown author' }}</div>
            <div class="text-body-secondary small">
              @if (b.year) { {{ b.year }} }
              @if (b.year && b.publisher) { · }
              {{ b.publisher }}
            </div>
            @if (b.isbn) {
              <div class="text-body-secondary small font-monospace">ISBN {{ b.isbn }}</div>
            }
            @if (b.source === 'scan' && b.raw_text && b.raw_text !== b.title) {
              <div class="small text-body-tertiary fst-italic text-truncate" [title]="'Read on spine: ' + b.raw_text">
                “{{ b.raw_text }}”
              </div>
            }
          </div>
        </div>

        <div class="card-footer bg-transparent small">
          @if (searching()) {
            <span class="text-body-secondary"><span class="spinner-border spinner-border-sm me-1"></span>Searching shops for offers…</span>
          } @else if (b.offer_count) {
            <ul class="list-unstyled mb-1">
              @for (o of b.top_offers; track o.id) {
                <li class="d-flex align-items-center gap-2">
                  <a [href]="o.url" target="_blank" rel="noopener noreferrer" class="text-truncate flex-grow-1 text-decoration-none"
                     [title]="o.site_name + (o.condition ? ' · ' + o.condition : '')">
                    <i class="bi bi-shop me-1"></i>{{ o.site_name }}
                    @if (o.condition) { <span class="text-body-secondary">· {{ o.condition }}</span> }
                  </a>
                  <strong class="text-nowrap">
                    @if (o.price !== null) { {{ +o.price | currency: (o.currency || 'EUR') }} } @else { – }
                  </strong>
                </li>
              }
            </ul>
            <a [routerLink]="['/offers']" [queryParams]="{ book: b.id, kind: 'sale' }" class="text-decoration-none">
              All {{ b.offer_count }} offer{{ b.offer_count === 1 ? '' : 's' }} <i class="bi bi-arrow-right"></i>
            </a>
          } @else if (b.offers_checked_at) {
            <span class="text-body-secondary"><i class="bi bi-tag me-1"></i>No sale offers found</span>
          } @else {
            <span class="text-body-secondary"><i class="bi bi-tag me-1"></i>Offers not searched yet</span>
          }
          @if (!searching() && b.wanted_count) {
            <div class="mt-2 pt-2 border-top">
              <div class="fw-semibold text-success-emphasis mb-1">
                <i class="bi bi-person-raised-hand me-1"></i>{{ b.wanted_count }} buy request{{ b.wanted_count === 1 ? '' : 's' }}
              </div>
              <ul class="list-unstyled mb-1">
                @for (w of b.top_wanted; track w.id) {
                  <li class="d-flex align-items-center gap-2">
                    <a [href]="w.url" target="_blank" rel="noopener noreferrer" class="text-truncate flex-grow-1 text-decoration-none"
                       [title]="w.title + ' – ' + w.site_name">
                      {{ w.title }}
                      @if (w.location) { <span class="text-body-secondary">· {{ w.location }}</span> }
                    </a>
                    <span class="text-nowrap">
                      @if (w.price !== null) { <strong>{{ +w.price | currency: (w.currency || 'EUR') }}</strong> }
                      @if (w.price_note) { <span class="text-body-secondary">{{ w.price_note }}</span> }
                    </span>
                  </li>
                }
              </ul>
              <a [routerLink]="['/offers']" [queryParams]="{ book: b.id, kind: 'wanted' }" class="text-decoration-none">
                All buy requests <i class="bi bi-arrow-right"></i>
              </a>
            </div>
          }
          @if (offerErrors() && !searching()) {
            <div class="text-warning-emphasis" [title]="offerErrors()"><i class="bi bi-exclamation-triangle me-1"></i>Some shops failed</div>
          }
          @if (error()) {
            <div class="text-danger">{{ error() }}</div>
          }
        </div>

        <div class="card-footer bg-transparent d-flex gap-1 flex-wrap">
          @if (b.status === 'discovered') {
            <button class="btn btn-sm btn-success" (click)="confirm()" [disabled]="busy()" title="Looks right – save to library">
              <i class="bi bi-check2"></i> Save
            </button>
          }
          <button class="btn btn-sm btn-outline-primary" (click)="editing.set(true)" [disabled]="busy()" title="Edit">
            <i class="bi bi-pencil"></i> Edit
          </button>
          <button class="btn btn-sm btn-outline-secondary" (click)="findOffers()" [disabled]="busy() || searching()"
                  title="Search shops for offers again">
            <i class="bi bi-arrow-clockwise"></i> Offers
          </button>
          <button class="btn btn-sm btn-outline-danger ms-auto" (click)="remove()" [disabled]="busy()" title="Delete">
            <i class="bi bi-trash"></i>
          </button>
        </div>
      }
    </div>
  `,
})
export class BookCard {
  private api = inject(ApiService);
  private offerQueue = inject(OfferSearchQueue);

  readonly book = input.required<Book>();
  readonly highlight = input(false);
  readonly changed = output<Book>();
  readonly removed = output<number>();
  readonly hovered = output<number | null>();

  readonly editing = signal(false);
  readonly busy = signal(false);
  readonly searching = computed(() => this.offerQueue.pending().has(this.book().id));
  readonly coverFailed = signal(false);
  readonly error = signal('');
  readonly offerErrors = computed(() => this.offerQueue.errors()[this.book().id] ?? '');

  confidenceClass(c: number): string {
    return c >= 0.8 ? 'text-bg-light text-success' : c >= 0.5 ? 'text-bg-light text-warning-emphasis' : 'text-bg-light text-danger';
  }

  save(data: BookInput): void {
    // Saving an edited discovered book also confirms it.
    this.update({ ...data, status: 'saved' }, () => this.editing.set(false));
  }

  confirm(): void {
    this.update({ status: 'saved' });
  }

  remove(): void {
    if (!confirm(`Delete “${this.book().title}”?`)) return;
    this.busy.set(true);
    this.api.deleteBook(this.book().id).subscribe({
      next: () => {
        this.offerQueue.cancel(this.book().id);
        this.removed.emit(this.book().id);
      },
      error: (e) => this.fail(e),
    });
  }

  /** Results arrive via OfferSearchQueue.updated$, which the page uses to refresh this cell. */
  findOffers(): void {
    this.error.set('');
    this.offerQueue.enqueue([this.book().id]);
  }

  private update(data: Partial<BookInput>, done?: () => void): void {
    this.busy.set(true);
    this.error.set('');
    this.api.updateBook(this.book().id, data).subscribe({
      next: (b) => {
        this.busy.set(false);
        this.coverFailed.set(false);
        this.changed.emit(b);
        done?.();
      },
      error: (e) => this.fail(e),
    });
  }

  private fail(e: unknown): void {
    this.busy.set(false);
    this.error.set(errorMessage(e));
  }
}
