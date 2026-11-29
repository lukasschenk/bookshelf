import { HttpClient, HttpErrorResponse, HttpEvent, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Book, BookInput, Offer, OfferSearchResult, OfferSite, Scan } from './models';

const API = '/api';

function params(obj: Record<string, string | number | undefined | null>): HttpParams {
  let p = new HttpParams();
  for (const [k, v] of Object.entries(obj)) {
    if (v !== undefined && v !== null && v !== '') p = p.set(k, String(v));
  }
  return p;
}

/** Turn a DRF error response into one readable message. */
export function errorMessage(err: unknown): string {
  if (err instanceof HttpErrorResponse) {
    if (err.status === 0) return 'Server not reachable.';
    const body = err.error;
    if (typeof body === 'string') return body || err.message;
    if (body?.detail) return body.detail;
    if (body?.error) return body.error;
    if (body && typeof body === 'object') {
      return Object.entries(body)
        .map(([field, msgs]) => {
          const text = Array.isArray(msgs) ? msgs.join(' ') : String(msgs);
          return field === 'non_field_errors' ? text : `${field}: ${text}`;
        })
        .join(' ');
    }
    return err.message;
  }
  return String(err);
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);

  // --- books ---------------------------------------------------------------
  listBooks(filter: { status?: string; source?: string; scan?: number; search?: string } = {}): Observable<Book[]> {
    return this.http.get<Book[]>(`${API}/books/`, { params: params(filter) });
  }

  getBook(id: number): Observable<Book> {
    return this.http.get<Book>(`${API}/books/${id}/`);
  }

  createBook(data: BookInput): Observable<Book> {
    return this.http.post<Book>(`${API}/books/`, data);
  }

  updateBook(id: number, data: Partial<BookInput>): Observable<Book> {
    return this.http.patch<Book>(`${API}/books/${id}/`, data);
  }

  deleteBook(id: number): Observable<void> {
    return this.http.delete<void>(`${API}/books/${id}/`);
  }

  saveBooks(ids: number[]): Observable<{ updated: number }> {
    return this.http.post<{ updated: number }>(`${API}/books/bulk-save/`, { ids });
  }

  // --- scans ---------------------------------------------------------------
  /** Upload a photo; emits progress events, the body is the queued scan (status "pending"). */
  uploadScan(file: File): Observable<HttpEvent<Scan>> {
    const form = new FormData();
    form.append('image', file);
    return this.http.post<Scan>(`${API}/scans/`, form, { reportProgress: true, observe: 'events' });
  }

  listScans(filter: { ids?: number[]; active?: boolean; limit?: number } = {}): Observable<Scan[]> {
    return this.http.get<Scan[]>(`${API}/scans/`, {
      params: params({ ids: filter.ids?.join(','), active: filter.active ? 1 : undefined, limit: filter.limit }),
    });
  }

  retryScan(id: number): Observable<Scan> {
    return this.http.post<Scan>(`${API}/scans/${id}/retry/`, {});
  }

  deleteScan(id: number): Observable<void> {
    return this.http.delete<void>(`${API}/scans/${id}/`);
  }

  // --- offers --------------------------------------------------------------
  bookOffers(bookId: number): Observable<Offer[]> {
    return this.http.get<Offer[]>(`${API}/books/${bookId}/offers/`);
  }

  searchOffers(bookId: number, sources?: string[]): Observable<OfferSearchResult> {
    return this.http.post<OfferSearchResult>(`${API}/books/${bookId}/search-offers/`, sources ? { sources } : {});
  }

  listOffers(filter: { kind?: string; site?: string; book?: number } = {}): Observable<Offer[]> {
    return this.http.get<Offer[]>(`${API}/offers/`, { params: params(filter) });
  }

  offerSites(): Observable<OfferSite[]> {
    return this.http.get<OfferSite[]>(`${API}/offers/sites/`);
  }
}
