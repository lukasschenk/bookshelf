import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { ApiService, errorMessage } from '../../core/api.service';
import { Book, Offer, OfferKind, OfferSite } from '../../core/models';

interface SiteGroup {
  key: string;
  name: string;
  offers: Offer[];
}

@Component({
  selector: 'app-offers',
  imports: [FormsModule, RouterLink, CurrencyPipe, DatePipe],
  template: `
    <div class="d-flex flex-wrap align-items-end justify-content-between gap-2 mb-3">
      <div>
        <h1 class="h3 mb-0">Offers</h1>
        <p class="text-body-secondary mb-0">
          What the scraper found for your books: copies <strong>for sale</strong>, and <strong>buy requests</strong> from
          people who want to buy them.
        </p>
      </div>
    </div>

    <ul class="nav nav-tabs mb-3">
      <li class="nav-item">
        <button class="nav-link" [class.active]="kind() === 'sale'" (click)="setKind('sale')">
          <i class="bi bi-tags me-1"></i>For sale <span class="badge text-bg-secondary ms-1">{{ countKind('sale') }}</span>
        </button>
      </li>
      <li class="nav-item">
        <button class="nav-link" [class.active]="kind() === 'wanted'" (click)="setKind('wanted')">
          <i class="bi bi-person-raised-hand me-1"></i>Buy requests
          <span class="badge text-bg-success ms-1">{{ countKind('wanted') }}</span>
        </button>
      </li>
    </ul>

    <div class="row g-4">
      <!-- Filters / sites -->
      <div class="col-lg-3">
        <div class="card shadow-sm mb-3">
          <div class="card-body">
            <label class="form-label small fw-semibold" for="bookFilter">Book</label>
            <select id="bookFilter" class="form-select form-select-sm mb-3" [ngModel]="bookId()"
                    (ngModelChange)="selectBook($event)">
              <option [ngValue]="null">All books</option>
              @for (b of books(); track b.id) {
                <option [ngValue]="b.id">{{ b.title }}{{ b.author ? ' – ' + b.author : '' }}</option>
              }
            </select>
            @if (selectedBook(); as sb) {
              <button class="btn btn-sm btn-primary w-100" (click)="searchNow(sb)" [disabled]="searching()">
                @if (searching()) {
                  <span class="spinner-border spinner-border-sm me-1"></span>Searching…
                } @else {
                  <i class="bi bi-arrow-clockwise me-1"></i>Search again now
                }
              </button>
              @if (sb.offers_checked_at) {
                <div class="small text-body-secondary mt-1">Last checked {{ sb.offers_checked_at | date: 'short' }}</div>
              }
            }
          </div>
        </div>

        <div class="list-group shadow-sm">
          <button type="button" class="list-group-item list-group-item-action d-flex justify-content-between"
                  [class.active]="!site()" (click)="site.set(null)">
            All sources <span class="badge text-bg-secondary rounded-pill">{{ countKind(kind()) }}</span>
          </button>
          @for (s of kindSites(); track s.key) {
            <button type="button" class="list-group-item list-group-item-action d-flex justify-content-between"
                    [class.active]="site() === s.key" (click)="site.set(s.key)">
              {{ s.name }} <span class="badge text-bg-secondary rounded-pill">{{ countSite(s.key) }}</span>
            </button>
          }
        </div>
      </div>

      <!-- Listings grouped by source -->
      <div class="col-lg-9">
        @if (error()) {
          <div class="alert alert-danger">{{ error() }}</div>
        }
        @if (searchErrors()) {
          <div class="alert alert-warning small"><i class="bi bi-exclamation-triangle me-1"></i>{{ searchErrors() }}</div>
        }
        @if (loading()) {
          <div class="text-center my-5"><span class="spinner-border text-primary"></span></div>
        } @else if (!groups().length) {
          <div class="text-center text-body-secondary my-5">
            @if (kind() === 'sale') {
              <i class="bi bi-tags fs-1 d-block mb-2"></i>
              No sale offers yet. Offers are searched automatically after a scan or when you add a book.
            } @else {
              <i class="bi bi-person-raised-hand fs-1 d-block mb-2"></i>
              Nobody is currently looking for {{ selectedBook() ? 'this book' : 'your books' }}.
              <div class="small">Buy requests are classified "wanted" ads – they are rare except for popular titles.</div>
            }
            <div class="small mt-2">Browse <a routerLink="/library">My books</a>.</div>
          </div>
        }

        @for (g of groups(); track g.key) {
          <div class="card shadow-sm mb-4">
            <div class="card-header d-flex justify-content-between align-items-center">
              <span class="fw-semibold"><i class="bi me-1" [class.bi-shop]="kind() === 'sale'"
                                           [class.bi-megaphone]="kind() === 'wanted'"></i>{{ g.name }}</span>
              <span class="small text-body-secondary">{{ g.offers.length }} {{ kind() === 'sale' ? 'offer(s)' : 'request(s)' }}</span>
            </div>
            <div class="table-responsive">
              @if (kind() === 'sale') {
                <table class="table table-hover table-sm align-middle mb-0">
                  <thead class="table-light">
                    <tr>
                      @if (!bookId()) { <th>Your book</th> }
                      <th>Offer</th>
                      <th>Condition</th>
                      <th>Seller</th>
                      <th class="text-end">Price</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (o of g.offers; track o.id) {
                      <tr>
                        @if (!bookId()) {
                          <td class="small"><a href="" (click)="$event.preventDefault(); selectBook(o.book)">{{ o.book_title }}</a></td>
                        }
                        <td>
                          <div class="small fw-semibold">{{ o.title }}</div>
                          @if (o.author) { <div class="small text-body-secondary">{{ o.author }}</div> }
                        </td>
                        <td><span class="badge" [class]="conditionClass(o.condition)">{{ o.condition || '–' }}</span></td>
                        <td class="small text-truncate" style="max-width: 180px" [title]="o.seller">{{ o.seller || '–' }}</td>
                        <td class="text-end text-nowrap">
                          @if (o.price !== null) {
                            <strong>{{ +o.price | currency: (o.currency || 'EUR') }}</strong>
                          } @else { – }
                          @if (o.shipping !== null) {
                            <div class="small text-body-secondary">+ {{ +o.shipping | currency: (o.currency || 'EUR') }} shipping</div>
                          }
                        </td>
                        <td class="text-end">
                          <a class="btn btn-sm btn-outline-primary" [href]="o.url" target="_blank" rel="noopener noreferrer"
                             title="Open offer"><i class="bi bi-box-arrow-up-right"></i></a>
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              } @else {
                <table class="table table-hover table-sm align-middle mb-0">
                  <thead class="table-light">
                    <tr>
                      @if (!bookId()) { <th>Your book</th> }
                      <th>Request</th>
                      <th>Location</th>
                      <th>Posted</th>
                      <th class="text-end">Will pay</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (o of g.offers; track o.id) {
                      <tr>
                        @if (!bookId()) {
                          <td class="small"><a href="" (click)="$event.preventDefault(); selectBook(o.book)">{{ o.book_title }}</a></td>
                        }
                        <td style="max-width: 360px">
                          <div class="small fw-semibold">{{ o.title }}</div>
                          @if (o.description) {
                            <div class="small text-body-secondary text-truncate" [title]="o.description">{{ o.description }}</div>
                          }
                          @if (o.condition) { <span class="badge text-bg-light border">{{ o.condition }}</span> }
                        </td>
                        <td class="small">{{ o.location || '–' }}</td>
                        <td class="small text-nowrap">{{ o.posted || '–' }}</td>
                        <td class="text-end text-nowrap">
                          @if (o.price !== null) { <strong>{{ +o.price | currency: (o.currency || 'EUR') }}</strong> }
                          @if (o.price_note) { <span class="text-body-secondary small ms-1">{{ o.price_note }}</span> }
                          @if (o.price === null && !o.price_note) { – }
                        </td>
                        <td class="text-end">
                          <a class="btn btn-sm btn-outline-success" [href]="o.url" target="_blank" rel="noopener noreferrer"
                             title="Open ad to contact the buyer"><i class="bi bi-chat-dots"></i></a>
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              }
            </div>
          </div>
        }
      </div>
    </div>
  `,
})
export class OffersPage implements OnInit {
  private api = inject(ApiService);
  private router = inject(Router);

  /** ?book=<id> and ?kind=sale|wanted from the URL (component input binding). */
  readonly book = input<string | undefined>();
  readonly kindParam = input<string | undefined>(undefined, { alias: 'kind' });

  readonly books = signal<Book[]>([]);
  readonly sites = signal<OfferSite[]>([]);
  /** All listings (both kinds) for the current book filter. */
  readonly offers = signal<Offer[]>([]);
  readonly bookId = signal<number | null>(null);
  readonly kind = computed<OfferKind>(() => (this.kindParam() === 'wanted' ? 'wanted' : 'sale'));
  readonly site = signal<string | null>(null);
  readonly loading = signal(true);
  readonly searching = signal(false);
  readonly error = signal('');
  readonly searchErrors = signal('');

  readonly selectedBook = computed(() => this.books().find((b) => b.id === this.bookId()) ?? null);
  readonly kindSites = computed(() => this.sites().filter((s) => s.kind === this.kind()));

  readonly groups = computed<SiteGroup[]>(() => {
    const names = new Map(this.sites().map((s) => [s.key, s.name]));
    const bySite = new Map<string, SiteGroup>();
    for (const o of this.offers()) {
      if (o.kind !== this.kind() || (this.site() && o.site !== this.site())) continue;
      if (!bySite.has(o.site)) bySite.set(o.site, { key: o.site, name: names.get(o.site) ?? o.site_name, offers: [] });
      bySite.get(o.site)!.offers.push(o);
    }
    return [...bySite.values()];
  });

  constructor() {
    effect(() => {
      const id = this.book();
      untracked(() => {
        this.bookId.set(id ? Number(id) : null);
        this.loadOffers();
      });
    });
    // Switching tabs resets the source filter (sources differ per kind).
    effect(() => {
      this.kind();
      untracked(() => this.site.set(null));
    });
  }

  ngOnInit(): void {
    this.api.listBooks().subscribe((b) => this.books.set(b));
    this.api.offerSites().subscribe((s) => this.sites.set(s));
  }

  countKind(kind: OfferKind): number {
    return this.offers().filter((o) => o.kind === kind).length;
  }

  countSite(site: string): number {
    return this.offers().filter((o) => o.site === site).length;
  }

  setKind(kind: OfferKind): void {
    this.router.navigate([], { queryParams: { kind }, queryParamsHandling: 'merge' });
  }

  selectBook(id: number | null): void {
    this.searchErrors.set('');
    this.router.navigate([], { queryParams: { book: id ?? null }, queryParamsHandling: 'merge' });
  }

  loadOffers(): void {
    this.loading.set(true);
    this.api.listOffers({ book: this.bookId() ?? undefined }).subscribe({
      next: (o) => {
        this.offers.set(o);
        this.loading.set(false);
      },
      error: (e) => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }

  searchNow(book: Book): void {
    this.searching.set(true);
    this.searchErrors.set('');
    this.api.searchOffers(book.id).subscribe({
      next: (r) => {
        this.offers.set(r.offers);
        const errs = Object.entries(r.errors).map(([k, v]) => `${this.siteName(k)}: ${v}`);
        this.searchErrors.set(errs.length ? `Some sources could not be searched – ${errs.join('; ')}` : '');
        this.books.update((list) => list.map((b) => (b.id === r.book.id ? r.book : b)));
        this.searching.set(false);
      },
      error: (e) => {
        this.error.set(errorMessage(e));
        this.searching.set(false);
      },
    });
  }

  conditionClass(c: string): string {
    if (c === 'new') return 'text-bg-success';
    if (c === 'e-book') return 'text-bg-info';
    if (c === 'used') return 'text-bg-secondary';
    return 'text-bg-light border';
  }

  private siteName(key: string): string {
    return this.sites().find((s) => s.key === key)?.name ?? key;
  }
}
