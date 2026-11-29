export interface User {
  id: number;
  username: string;
  email: string;
  date_joined: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export type BookStatus = 'discovered' | 'saved';
export type BookSource = 'scan' | 'manual';

export interface Book {
  id: number;
  scan: number | null;
  title: string;
  author: string;
  isbn: string;
  publisher: string;
  year: number | null;
  cover_url: string;
  notes: string;
  source: BookSource;
  status: BookStatus;
  raw_text: string;
  confidence: number | null;
  bbox: [number, number, number, number] | null;
  offer_count: number;
  best_price: string | null;
  best_currency: string | null;
  /** The cheapest few offers (max. 3), for display in the grid cell. */
  top_offers: OfferSummary[];
  /** Number of buy requests (people who want to buy this book). */
  wanted_count: number;
  top_wanted: OfferSummary[];
  offers_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

/** Fields the user can edit. */
export type BookInput = Pick<Book, 'title' | 'author' | 'isbn' | 'publisher' | 'year' | 'notes'> &
  Partial<Pick<Book, 'status' | 'cover_url'>>;

export type ScanStatus = 'pending' | 'processing' | 'done' | 'failed';

export interface Scan {
  id: number;
  image: string;
  original_name: string;
  status: ScanStatus;
  error: string;
  duplicates: number;
  book_count: number;
  /** Place in the processing queue while pending (1 = next). */
  queue_position: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  books: Book[];
}

export interface Offer {
  id: number;
  kind: OfferKind;
  book: number;
  book_title: string;
  book_author: string;
  site: string;
  site_name: string;
  title: string;
  author: string;
  price: string | null;
  currency: string;
  shipping: string | null;
  condition: string;
  seller: string;
  url: string;
  image_url: string;
  price_note: string;
  location: string;
  description: string;
  posted: string;
  fetched_at: string;
}

export type OfferKind = 'sale' | 'wanted';

export interface OfferSummary {
  id: number;
  site: string;
  site_name: string;
  title: string;
  price: string | null;
  currency: string;
  price_note: string;
  condition: string;
  location: string;
  url: string;
}

export interface OfferSite {
  key: string;
  name: string;
  kind: OfferKind;
  offer_count: number;
}

export interface OfferSearchResult {
  book: Book;
  offers: Offer[];
  found: number;
  errors: Record<string, string>;
}
