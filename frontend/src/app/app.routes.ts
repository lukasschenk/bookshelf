import { Routes } from '@angular/router';

import { authGuard, guestGuard } from './core/auth.guard';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'scan' },
  {
    path: 'login',
    canActivate: [guestGuard],
    title: 'Login · Bookworm',
    loadComponent: () => import('./pages/login/login').then((m) => m.LoginPage),
  },
  {
    path: 'register',
    canActivate: [guestGuard],
    title: 'Register · Bookworm',
    loadComponent: () => import('./pages/register/register').then((m) => m.RegisterPage),
  },
  {
    path: 'scan',
    canActivate: [authGuard],
    title: 'Scan · Bookworm',
    loadComponent: () => import('./pages/scan/scan').then((m) => m.ScanPage),
  },
  {
    path: 'library',
    canActivate: [authGuard],
    title: 'My books · Bookworm',
    loadComponent: () => import('./pages/library/library').then((m) => m.LibraryPage),
  },
  {
    path: 'offers',
    canActivate: [authGuard],
    title: 'Offers · Bookworm',
    loadComponent: () => import('./pages/offers/offers').then((m) => m.OffersPage),
  },
  { path: '**', redirectTo: 'scan' },
];
