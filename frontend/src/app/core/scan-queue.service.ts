import { HttpEventType } from '@angular/common/http';
import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';
import { Subject, Subscription } from 'rxjs';

import { ApiService, errorMessage } from './api.service';
import { AuthService } from './auth.service';
import { Scan, ScanStatus } from './models';
import { OfferSearchQueue } from './offer-search-queue.service';

export const MAX_FILE_MB = 25;
const PARALLEL_UPLOADS = 2;
const POLL_MS = 2500;
const RESTORE_LIMIT = 12;

export type ScanPhase = 'uploading' | ScanStatus;

/** One photo on its way through upload → queue → recognition. */
export interface ScanJob {
  key: string;
  name: string;
  /** Local object URL while uploading, afterwards the server image. */
  previewUrl: string;
  phase: ScanPhase;
  /** Upload progress 0..100. */
  progress: number;
  scan: Scan | null;
  error: string;
}

/**
 * Background scanning: photos are uploaded right after they are picked and recognised on the
 * server while the user keeps working (adding more photos, editing books, switching pages).
 * Lives at root level so progress isn't lost when navigating.
 */
@Injectable({ providedIn: 'root' })
export class ScanQueueService {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private offerQueue = inject(OfferSearchQueue);

  readonly jobs = signal<ScanJob[]>([]);
  /** Photos still uploading, queued or being recognised. */
  readonly activeCount = computed(() => this.jobs().filter((j) => isActive(j.phase)).length);
  /** Emits each scan when its recognition has finished successfully (with its books). */
  readonly completed$ = new Subject<Scan>();

  private seq = 0;
  private waiting: { key: string; file: File }[] = [];
  private uploads = new Map<string, Subscription>();
  private pollTimer: ReturnType<typeof setTimeout> | null = null;
  private restored = false;

  constructor() {
    effect(() => {
      const loggedIn = this.auth.isLoggedIn();
      untracked(() => (loggedIn ? this.restore() : this.reset()));
    });
  }

  /** Queue photos for upload + recognition. Invalid files show up as failed jobs. */
  add(files: Iterable<File>): void {
    const fresh: ScanJob[] = [];
    for (const file of files) {
      const key = `job${++this.seq}`;
      const problem = !file.type.startsWith('image/')
        ? 'Not an image file.'
        : file.size > MAX_FILE_MB * 1024 * 1024
          ? `Larger than ${MAX_FILE_MB} MB.`
          : '';
      fresh.push({
        key,
        name: file.name,
        previewUrl: problem ? '' : URL.createObjectURL(file),
        phase: problem ? 'failed' : 'uploading',
        progress: 0,
        scan: null,
        error: problem,
      });
      if (!problem) this.waiting.push({ key, file });
    }
    this.jobs.update((list) => [...fresh, ...list]);
    this.pumpUploads();
  }

  retry(job: ScanJob): void {
    if (!job.scan) return;
    this.api.retryScan(job.scan.id).subscribe({
      next: (scan) => this.applyScan(job.key, scan),
      error: (e) => this.patch(job.key, { error: errorMessage(e) }),
    });
  }

  /** Remove a photo from the list (its books stay in the library). */
  dismiss(job: ScanJob): void {
    if (job.phase === 'processing') return; // can't stop recognition halfway
    this.uploads.get(job.key)?.unsubscribe();
    this.uploads.delete(job.key);
    this.waiting = this.waiting.filter((w) => w.key !== job.key);
    if (job.scan) this.api.deleteScan(job.scan.id).subscribe({ error: () => undefined });
    if (job.previewUrl.startsWith('blob:')) URL.revokeObjectURL(job.previewUrl);
    this.jobs.update((list) => list.filter((j) => j.key !== job.key));
    this.pumpUploads();
  }

  // --- uploads --------------------------------------------------------------
  private pumpUploads(): void {
    while (this.uploads.size < PARALLEL_UPLOADS && this.waiting.length) {
      const { key, file } = this.waiting.shift()!;
      const sub = this.api.uploadScan(file).subscribe({
        next: (event) => {
          if (event.type === HttpEventType.UploadProgress && event.total) {
            this.patch(key, { progress: Math.round((100 * event.loaded) / event.total) });
          } else if (event.type === HttpEventType.Response && event.body) {
            this.applyScan(key, event.body);
          }
        },
        error: (e) => this.patch(key, { phase: 'failed', error: errorMessage(e) }),
      });
      sub.add(() => {
        this.uploads.delete(key);
        this.pumpUploads();
      });
      this.uploads.set(key, sub);
    }
  }

  // --- polling --------------------------------------------------------------
  private schedulePoll(): void {
    if (this.pollTimer) return;
    this.pollTimer = setTimeout(() => {
      this.pollTimer = null;
      this.poll();
    }, POLL_MS);
  }

  private poll(): void {
    const ids = this.jobs()
      .filter((j) => j.scan && isActive(j.phase))
      .map((j) => j.scan!.id);
    if (!ids.length) return;
    this.api.listScans({ ids }).subscribe({
      next: (scans) => {
        for (const scan of scans) {
          const job = this.jobs().find((j) => j.scan?.id === scan.id);
          if (job) this.applyScan(job.key, scan);
        }
        // Scans deleted meanwhile (e.g. in another tab) would otherwise be polled forever.
        const seen = new Set(scans.map((s) => s.id));
        this.jobs.update((list) => list.filter((j) => !j.scan || !isActive(j.phase) || seen.has(j.scan.id)));
        this.schedulePoll();
      },
      error: () => this.schedulePoll(), // transient network problem: try again
    });
  }

  private applyScan(key: string, scan: Scan): void {
    const before = this.jobs().find((j) => j.key === key);
    if (!before) return;
    const finishedNow = scan.status === 'done' && before.phase !== 'done';
    if (before.previewUrl.startsWith('blob:') && !isActive(scan.status)) {
      URL.revokeObjectURL(before.previewUrl);
    }
    this.patch(key, {
      scan,
      phase: scan.status,
      progress: 100,
      error: scan.error,
      previewUrl: before.previewUrl.startsWith('blob:') && isActive(scan.status) ? before.previewUrl : scan.image,
    });
    if (finishedNow) {
      this.offerQueue.enqueue(scan.books.map((b) => b.id));
      this.completed$.next(scan);
    }
    if (isActive(scan.status)) this.schedulePoll();
  }

  // --- session --------------------------------------------------------------
  /** Show the latest scans again after a reload, and resume tracking unfinished ones. */
  private restore(): void {
    if (this.restored) return;
    this.restored = true;
    this.api.listScans({ limit: RESTORE_LIMIT }).subscribe((scans) => {
      const known = new Set(this.jobs().map((j) => j.scan?.id));
      const restored: ScanJob[] = scans
        .filter((s) => !known.has(s.id))
        .map((s) => ({
          key: `job${++this.seq}`,
          name: s.original_name || `Scan #${s.id}`,
          previewUrl: s.image,
          phase: s.status,
          progress: 100,
          scan: s,
          error: s.error,
        }));
      this.jobs.update((list) => [...list, ...restored]);
      if (restored.some((j) => isActive(j.phase))) this.schedulePoll();
    });
  }

  private reset(): void {
    this.uploads.forEach((s) => s.unsubscribe());
    this.uploads.clear();
    this.waiting = [];
    if (this.pollTimer) clearTimeout(this.pollTimer);
    this.pollTimer = null;
    for (const j of this.jobs()) if (j.previewUrl.startsWith('blob:')) URL.revokeObjectURL(j.previewUrl);
    this.jobs.set([]);
    this.restored = false;
  }

  private patch(key: string, changes: Partial<ScanJob>): void {
    this.jobs.update((list) => list.map((j) => (j.key === key ? { ...j, ...changes } : j)));
  }
}

export function isActive(phase: ScanPhase): boolean {
  return phase === 'uploading' || phase === 'pending' || phase === 'processing';
}
