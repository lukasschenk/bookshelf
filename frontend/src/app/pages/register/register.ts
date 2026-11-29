import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';

@Component({
  selector: 'app-register',
  imports: [FormsModule, RouterLink],
  template: `
    <div class="row justify-content-center">
      <div class="col-sm-10 col-md-7 col-lg-5">
        <div class="card shadow-sm">
          <div class="card-body p-4">
            <h1 class="h4 mb-4"><i class="bi bi-person-plus me-2"></i>Create account</h1>
            @if (error()) {
              <div class="alert alert-danger py-2">{{ error() }}</div>
            }
            <form #f="ngForm" (ngSubmit)="submit()">
              <div class="mb-3">
                <label class="form-label" for="username">Username</label>
                <input id="username" name="username" class="form-control" [(ngModel)]="username" required autofocus
                       autocomplete="username" pattern="[\\w.@+\\-]+" #u="ngModel" [class.is-invalid]="u.touched && u.invalid" />
                <div class="invalid-feedback">Letters, digits and &#64;/./+/-/_ only.</div>
              </div>
              <div class="mb-3">
                <label class="form-label" for="email">Email</label>
                <input id="email" name="email" type="email" class="form-control" [(ngModel)]="email" required email
                       autocomplete="email" #m="ngModel" [class.is-invalid]="m.touched && m.invalid" />
                <div class="invalid-feedback">Please enter a valid email address.</div>
              </div>
              <div class="mb-3">
                <label class="form-label" for="password">Password</label>
                <input id="password" name="password" type="password" class="form-control" [(ngModel)]="password"
                       required minlength="8" autocomplete="new-password" />
                <div class="form-text">At least 8 characters, not entirely numeric.</div>
              </div>
              <div class="mb-4">
                <label class="form-label" for="password2">Repeat password</label>
                <input id="password2" name="password2" type="password" class="form-control" [(ngModel)]="password2"
                       required autocomplete="new-password" [class.is-invalid]="password2 && password2 !== password" />
                <div class="invalid-feedback">Passwords don't match.</div>
              </div>
              <button class="btn btn-primary w-100" [disabled]="f.invalid || password !== password2 || busy()">
                @if (busy()) { <span class="spinner-border spinner-border-sm me-2"></span> }
                Register
              </button>
            </form>
            <p class="text-center mt-3 mb-0 small">Already registered? <a routerLink="/login">Sign in</a></p>
          </div>
        </div>
      </div>
    </div>
  `,
})
export class RegisterPage {
  private auth = inject(AuthService);
  private router = inject(Router);

  username = '';
  email = '';
  password = '';
  password2 = '';
  readonly busy = signal(false);
  readonly error = signal('');

  submit(): void {
    this.busy.set(true);
    this.error.set('');
    this.auth.register(this.username.trim(), this.email.trim(), this.password).subscribe({
      next: () => this.router.navigate(['/scan']),
      error: (e) => {
        this.error.set(errorMessage(e));
        this.busy.set(false);
      },
    });
  }
}
