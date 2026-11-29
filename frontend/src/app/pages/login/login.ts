import { Component, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';

@Component({
  selector: 'app-login',
  imports: [FormsModule, RouterLink],
  template: `
    <div class="row justify-content-center">
      <div class="col-sm-10 col-md-7 col-lg-5">
        <div class="card shadow-sm">
          <div class="card-body p-4">
            <h1 class="h4 mb-4"><i class="bi bi-box-arrow-in-right me-2"></i>Sign in</h1>
            @if (error()) {
              <div class="alert alert-danger py-2">{{ error() }}</div>
            }
            <form #f="ngForm" (ngSubmit)="submit()">
              <div class="mb-3">
                <label class="form-label" for="username">Username or email</label>
                <input id="username" name="username" class="form-control" [(ngModel)]="username" required autofocus
                       autocomplete="username" />
              </div>
              <div class="mb-4">
                <label class="form-label" for="password">Password</label>
                <input id="password" name="password" type="password" class="form-control" [(ngModel)]="password"
                       required autocomplete="current-password" />
              </div>
              <button class="btn btn-primary w-100" [disabled]="f.invalid || busy()">
                @if (busy()) { <span class="spinner-border spinner-border-sm me-2"></span> }
                Sign in
              </button>
            </form>
            <p class="text-center mt-3 mb-0 small">No account yet? <a routerLink="/register">Register</a></p>
          </div>
        </div>
      </div>
    </div>
  `,
})
export class LoginPage {
  private auth = inject(AuthService);
  private router = inject(Router);

  readonly returnUrl = input<string>('/scan');

  username = '';
  password = '';
  readonly busy = signal(false);
  readonly error = signal('');

  submit(): void {
    this.busy.set(true);
    this.error.set('');
    this.auth.login(this.username.trim(), this.password).subscribe({
      next: () => this.router.navigateByUrl(this.returnUrl() || '/scan'),
      error: (e) => {
        this.error.set(errorMessage(e));
        this.busy.set(false);
      },
    });
  }
}
