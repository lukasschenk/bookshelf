import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subject, debounceTime } from 'rxjs';

import { ApiService, errorMessage } from '../../core/api.service';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { OfferSearchQueue } from '../../core/offer-search-queue.service';
import { ScanQueueService } from '../../core/scan-queue.service';
import { Book, BookInput } from '../../core/models';
import { BookCard } from '../../shared/book-card';
import { BookForm } from '../../shared/book-form';

type Filter = 'all' | 'saved' | 'discovered';

@Component({
  selector: 'app-library',
  imports: [BookCard, BookForm, FormsModule, RouterLink],
  template: `
    <div class="d-flex flex-wrap align-items-end justify-content-between gap-2 mb-3">
      <div>
        <h1 class="h3 mb-0">My books</h1>
        <p class="text-body-secondary mb-0">Everything you scanned or entered – saved and still-to-review.</p>
      </div>
      <a routerLink="/scan" class="btn btn-primary btn-sm"><i class="bi bi-camera me-1"></i>Scan more</a>
    </div>

    <div class="d-flex flex-wrap gap-2 align-items-center mb-3">
      <div class="btn-group btn-group-sm" role="group" aria-label="Filter by status">
        @for (f of filters; track f.key) {
          <button type="button" class="btn" [class.btn-primary]="filter() === f.key"
                  [class.btn-outline-primary]="filter() !== f.key" (click)="filter.set(f.key)">
            {{ f.label }} <span class="badge text-bg-light ms-1">{{ counts()[f.key] }}</span>
          </button>
        }
      </div>
      <div class="input-group input-group-sm ms-auto" style="max-width: 320px">
        <span class="input-group-text"><i class="bi bi-search"></i></span>
        <input class="form-control" placeholder="Search title, author, ISBN" [ngModel]="search()"
               (ngModelChange)="search$.next($event)" aria-label="Search" />
      </div>
      <select class="form-select form-select-sm w-auto" [ngModel]="sort()" (ngModelChange)="sort.set($event)" aria-label="Sort">
        <option value="new">Newest first</option>
        <option value="title">Title A–Z</option>
        <option value="author">Author A–Z</option>
        <option value="price">Cheapest offer</option>
      </select>
    </div>

    @if (error()) {
      <div class="alert alert-danger">{{ error() }}</div>
    }

    <div class="row row-cols-1 row-cols-sm-2 row-cols-lg-3 row-cols-xxl-4 g-3">
      <div class="col">
        @if (adding()) {
          <div class="card h-100 border-primary">
            <div class="card-header bg-transparent fw-semibold"><i class="bi bi-pencil-square me-1"></i>New book</div>
            <div class="card-body">
              <app-book-form submitLabel="Add" [busy]="addBusy()" [error]="addError()" (submitted)="addManual($event)"
                             (cancelled)="adding.set(false)" />
            </div>
          </div>
        } @else {
          <div class="card h-100 add-cell d-flex align-items-center justify-content-center" role="button" tabindex="0"
               (click)="adding.set(true)" (keydown.enter)="adding.set(true)">
            <div class="text-center"><i class="bi bi-plus-circle fs-2 d-block"></i>Add a book manually</div>
          </div>
        }
      </div>
      @for (book of visible(); track book.id) {
        <app-book-card [book]="book" (changed)="onChanged($event)" (removed)="onRemoved($event)" />
      }
    </div>

    @if (loading()) {
      <div class="text-center my-5"><span class="spinner-border text-primary"></span></div>
    } @else if (!visible().length) {
      <p class="text-center text-body-secondary mt-4">No books here yet.</p>
    }
  `,
})
export class LibraryPage implements OnInit {
  private api = inject(ApiService);
  private offerQueue = inject(OfferSearchQueue);
  private scans = inject(ScanQueueService);

  readonly filters: { key: Filter; label: string }[] = [
    { key: 'all', label: 'All' },
    { key: 'saved', label: 'Saved' },
    { key: 'discovered', label: 'Discovered' },
  ];

  readonly books = signal<Book[]>([]);
  readonly loading = signal(true);
  readonly error = signal('');
  readonly filter = signal<Filter>('all');
  readonly search = signal('');
  readonly sort = signal<'new' | 'title' | 'author' | 'price'>('new');
  readonly search$ = new Subject<string>();

  readonly adding = signal(false);
  readonly addBusy = signal(false);
  readonly addError = signal('');

  readonly counts = computed(() => {
    const all = this.books();
    return {
      all: all.length,
      saved: all.filter((b) => b.status === 'saved').length,
      discovered: all.filter((b) => b.status === 'discovered').length,
    };
  });

  readonly visible = computed(() => {
    const f = this.filter();
    const list = this.books().filter((b) => f === 'all' || b.status === f);
    const by = this.sort();
    const cmp = (a: string, b: string) => a.localeCompare(b, undefined, { sensitivity: 'base' });
    return [...list].sort((a, b) => {
      switch (by) {
        case 'title':
          return cmp(a.title, b.title);
        case 'author':
          return cmp(a.author || '~', b.author || '~');
        case 'price':
          return (a.best_price ? +a.best_price : Infinity) - (b.best_price ? +b.best_price : Infinity);
        default:
          return b.created_at.localeCompare(a.created_at);
      }
    });
  });

  constructor() {
    this.offerQueue.updated$.pipe(takeUntilDestroyed()).subscribe((b) => this.onChanged(b));
    // Books from photos that finish scanning in the background while this page is open.
    this.scans.completed$.pipe(takeUntilDestroyed()).subscribe((scan) => {
      const ids = new Set(scan.books.map((b) => b.id));
      this.books.update((l) => [...scan.books, ...l.filter((b) => !ids.has(b.id))]);
    });
    this.search$.pipe(debounceTime(300)).subscribe((q) => {
      this.search.set(q);
      this.load();
    });
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.api.listBooks({ search: this.search() }).subscribe({
      next: (b) => {
        this.books.set(b);
        this.loading.set(false);
      },
      error: (e) => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }

  addManual(data: BookInput): void {
    this.addBusy.set(true);
    this.addError.set('');
    this.api.createBook(data).subscribe({
      next: (b) => {
        this.books.update((l) => [b, ...l]);
        this.offerQueue.enqueue([b.id]);
        this.addBusy.set(false);
        this.adding.set(false);
      },
      error: (e) => {
        this.addBusy.set(false);
        this.addError.set(errorMessage(e));
      },
    });
  }

  onChanged(book: Book): void {
    this.books.update((l) => l.map((b) => (b.id === book.id ? book : b)));
  }

  onRemoved(id: number): void {
    this.books.update((l) => l.filter((b) => b.id !== id));
  }
}
