import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { ApiService, errorMessage } from '../../core/api.service';
import { Book, BookInput, Scan } from '../../core/models';
import { OfferSearchQueue } from '../../core/offer-search-queue.service';
import { MAX_FILE_MB, ScanJob, ScanQueueService, isActive } from '../../core/scan-queue.service';
import { BookCard } from '../../shared/book-card';
import { BookForm } from '../../shared/book-form';

@Component({
  selector: 'app-scan',
  imports: [BookCard, BookForm, RouterLink],
  templateUrl: './scan.html',
})
export class ScanPage implements OnInit {
  private api = inject(ApiService);
  private offerQueue = inject(OfferSearchQueue);
  protected readonly scans = inject(ScanQueueService);
  protected readonly maxFileMb = MAX_FILE_MB;
  protected readonly isActive = isActive;

  readonly dragOver = signal(false);
  /** Job shown large with its spine boxes. */
  readonly selectedKey = signal<string | null>(null);
  readonly imageSize = signal<{ w: number; h: number } | null>(null);

  readonly books = signal<Book[]>([]);
  readonly loading = signal(true);
  readonly adding = signal(false);
  readonly addBusy = signal(false);
  readonly addError = signal('');
  readonly hoverId = signal<number | null>(null);
  readonly bulkBusy = signal(false);

  readonly discovered = computed(() => this.books().filter((b) => b.status === 'discovered'));
  readonly selected = computed(() => this.scans.jobs().find((j) => j.key === this.selectedKey()) ?? null);

  /** Books of the selected scan that have a box on its photo. */
  readonly boxes = computed(() => {
    const size = this.imageSize();
    const scan = this.selected()?.scan;
    if (!size || !scan || scan.status !== 'done') return [];
    return this.books()
      .filter((b) => b.scan === scan.id && b.bbox)
      .map((b) => {
        const [x, y, w, h] = b.bbox!;
        return {
          id: b.id,
          title: b.title,
          matched: (b.confidence ?? 0) >= 0.6,
          style: {
            left: `${(x / size.w) * 100}%`,
            top: `${(y / size.h) * 100}%`,
            width: `${(w / size.w) * 100}%`,
            height: `${(h / size.h) * 100}%`,
          },
        };
      });
  });

  constructor() {
    this.offerQueue.updated$.pipe(takeUntilDestroyed()).subscribe((b) => this.onChanged(b));
    // A photo finished in the background: put its books into the grid.
    this.scans.completed$.pipe(takeUntilDestroyed()).subscribe((scan) => this.mergeScanBooks(scan));
  }

  ngOnInit(): void {
    // Everything that still needs reviewing (includes books of scans finished while away).
    this.api.listBooks({ status: 'discovered' }).subscribe({
      next: (b) => {
        this.books.update((current) => {
          const ids = new Set(b.map((x) => x.id));
          return [...b, ...current.filter((x) => !ids.has(x.id))];
        });
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  // --- photos ----------------------------------------------------------------
  onFileInput(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.addFiles(input.files);
    input.value = '';
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragOver.set(false);
    this.addFiles(event.dataTransfer?.files ?? null);
  }

  private addFiles(files: FileList | null): void {
    if (!files?.length) return;
    this.scans.add(Array.from(files));
    // Show the newest photo if nothing is selected yet.
    if (!this.selected()) this.select(this.scans.jobs()[0]);
  }

  select(job: ScanJob): void {
    if (this.selectedKey() === job.key) return;
    this.imageSize.set(null);
    this.selectedKey.set(job.key);
  }

  dismiss(job: ScanJob, event: Event): void {
    event.stopPropagation();
    if (this.selectedKey() === job.key) this.selectedKey.set(null);
    this.scans.dismiss(job);
  }

  retry(job: ScanJob, event: Event): void {
    event.stopPropagation();
    this.scans.retry(job);
  }

  onImageLoad(img: HTMLImageElement): void {
    this.imageSize.set({ w: img.naturalWidth, h: img.naturalHeight });
  }

  statusText(job: ScanJob): string {
    switch (job.phase) {
      case 'uploading':
        return `Uploading ${job.progress}%`;
      case 'pending':
        return job.scan?.queue_position && job.scan.queue_position > 1
          ? `Queued (#${job.scan.queue_position})`
          : 'Queued – starting soon';
      case 'processing':
        return 'Recognising books…';
      case 'done': {
        const s = job.scan!;
        if (!s.book_count && !s.duplicates) return 'No books recognised';
        return `${s.book_count} new book${s.book_count === 1 ? '' : 's'}` + (s.duplicates ? ` · ${s.duplicates} known` : '');
      }
      default:
        return 'Failed';
    }
  }

  private mergeScanBooks(scan: Scan): void {
    const ids = new Set(scan.books.map((b) => b.id));
    this.books.update((list) => [...scan.books, ...list.filter((b) => !ids.has(b.id))]);
  }

  // --- grid ------------------------------------------------------------------
  addManual(data: BookInput): void {
    this.addBusy.set(true);
    this.addError.set('');
    this.api.createBook(data).subscribe({
      next: (b) => {
        this.books.update((list) => [b, ...list]);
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
    this.books.update((list) => list.map((b) => (b.id === book.id ? book : b)));
  }

  onRemoved(id: number): void {
    this.books.update((list) => list.filter((b) => b.id !== id));
  }

  saveAll(): void {
    const ids = this.discovered().map((b) => b.id);
    if (!ids.length) return;
    this.bulkBusy.set(true);
    this.api.saveBooks(ids).subscribe({
      next: () => {
        const set = new Set(ids);
        this.books.update((list) => list.map((b) => (set.has(b.id) ? { ...b, status: 'saved' as const } : b)));
        this.bulkBusy.set(false);
      },
      error: () => this.bulkBusy.set(false),
    });
  }

  scrollToBook(id: number): void {
    document.getElementById(`book-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    this.hoverId.set(id);
  }
}
