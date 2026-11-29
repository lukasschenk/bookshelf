import { Component, OnInit, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { BookInput } from '../core/models';

/** Compact form to enter or edit book data; used inside a grid cell. */
@Component({
  selector: 'app-book-form',
  imports: [FormsModule],
  template: `
    <form #f="ngForm" (ngSubmit)="submitted.emit(normalise())" class="small">
      <div class="mb-2">
        <label class="form-label mb-0" [for]="id + '-title'">Title *</label>
        <input [id]="id + '-title'" name="title" class="form-control form-control-sm" [(ngModel)]="model.title"
               required maxlength="500" />
      </div>
      <div class="mb-2">
        <label class="form-label mb-0" [for]="id + '-author'">Author</label>
        <input [id]="id + '-author'" name="author" class="form-control form-control-sm" [(ngModel)]="model.author"
               maxlength="500" />
      </div>
      <div class="row g-2 mb-2">
        <div class="col-7">
          <label class="form-label mb-0" [for]="id + '-isbn'">ISBN</label>
          <input [id]="id + '-isbn'" name="isbn" class="form-control form-control-sm" [(ngModel)]="model.isbn"
                 pattern="[\\d\\- Xx]{10,17}" #isbn="ngModel" [class.is-invalid]="isbn.invalid" />
        </div>
        <div class="col-5">
          <label class="form-label mb-0" [for]="id + '-year'">Year</label>
          <input [id]="id + '-year'" name="year" type="number" class="form-control form-control-sm"
                 [(ngModel)]="model.year" min="0" max="2100" />
        </div>
      </div>
      <div class="mb-2">
        <label class="form-label mb-0" [for]="id + '-publisher'">Publisher</label>
        <input [id]="id + '-publisher'" name="publisher" class="form-control form-control-sm"
               [(ngModel)]="model.publisher" maxlength="255" />
      </div>
      <div class="mb-2">
        <label class="form-label mb-0" [for]="id + '-notes'">Notes</label>
        <textarea [id]="id + '-notes'" name="notes" rows="2" class="form-control form-control-sm"
                  [(ngModel)]="model.notes"></textarea>
      </div>
      @if (error()) {
        <div class="alert alert-danger py-1 px-2 mb-2">{{ error() }}</div>
      }
      <div class="d-flex gap-2 justify-content-end">
        <button type="button" class="btn btn-sm btn-outline-secondary" (click)="cancelled.emit()">Cancel</button>
        <button type="submit" class="btn btn-sm btn-primary" [disabled]="f.invalid || busy()">
          @if (busy()) { <span class="spinner-border spinner-border-sm me-1"></span> }
          <i class="bi bi-check-lg me-1"></i>{{ submitLabel() }}
        </button>
      </div>
    </form>
  `,
})
export class BookForm implements OnInit {
  private static seq = 0;
  protected readonly id = `bf${++BookForm.seq}`;

  readonly value = input<Partial<BookInput>>({});
  readonly submitLabel = input('Save');
  readonly busy = input(false);
  readonly error = input('');
  readonly submitted = output<BookInput>();
  readonly cancelled = output<void>();

  model: BookInput = { title: '', author: '', isbn: '', publisher: '', year: null, notes: '' };

  ngOnInit(): void {
    this.model = { ...this.model, ...this.value() };
  }

  normalise(): BookInput {
    const yr = this.model.year as unknown;
    return {
      ...this.model,
      title: this.model.title.trim(),
      author: (this.model.author ?? '').trim(),
      isbn: (this.model.isbn ?? '').replace(/[\s-]/g, ''),
      publisher: (this.model.publisher ?? '').trim(),
      year: yr === '' || yr === null || yr === undefined ? null : Number(yr),
    };
  }
}
