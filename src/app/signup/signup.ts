import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../core/services/auth-service';

/**
 * Component handling user registration, input validation, and privacy policy acceptance.
 */
@Component({
  selector: 'app-signup',
  standalone: true,
  imports: [FormsModule, RouterLink],
  templateUrl: './signup.html',
  styleUrl: './signup.scss',
})
export class Signup {
  private authService = inject(AuthService);
  private router = inject(Router);

  name = '';
  email = '';
  acceptedPrivacy = false;

  isLoading = signal(false);

  nameError = signal('');
  emailError = signal('');
  privacyError = signal('');
  successMessage = signal('');
  isCheckboxHovered = false;

  /** Icon path for the privacy-policy checkbox, reflecting checked and hover state. */
  get checkboxIconSrc(): string {
    if (this.acceptedPrivacy) {
      return this.isCheckboxHovered
        ? 'Assets/icons/checkbox-checked-hover.svg'
        : 'Assets/icons/checkbox-checked.svg';
    }
    return this.isCheckboxHovered
      ? 'Assets/icons/checkbox-default-hover.svg'
      : 'Assets/icons/checkbox-default.svg';
  }

  /** Validates the email field, setting `emailError` if blank or malformed. */
  validateEmailField(): void {
    const trimmedEmail = this.email.trim();

    if (!trimmedEmail) {
      this.emailError.set('This field is required');
      return;
    }

    if (!this.isValidEmail(trimmedEmail)) {
      this.emailError.set('Please enter a valid email address.');
      return;
    }

    this.emailError.set('');
  }

  /** Validates the name field, setting `nameError` if blank. */
  validateNameField(): void {
    if (!this.name.trim()) {
      this.nameError.set('This field is required');
    } else {
      this.nameError.set('');
    }
  }

  /** Re-validates the email field live, but only once it already has an error to clear. */
  onEmailChange(): void {
    if (!this.emailError()) {
      return;
    }

    this.validateEmailField();
  }

  /**
   * Navigates the user back to the login view.
   */
  goBackToLogin(): void {
    this.router.navigateByUrl('/login');
  }

  /**
   * Submits the signup form to register a new user account upon successful validation.
   */
  async onSignup(): Promise<void> {
    this.clearErrors();

    if (!this.validateForm()) {
      return;
    }

    this.isLoading.set(true);

    try {
      await this.authService.signUp(this.email.trim(), this.name.trim());
      this.successMessage.set(
        'Check your inbox if this address is new. The link expires in one hour. Wait a minute before resending.',
      );
    } catch (error: any) {
      this.emailError.set(
        error?.status === 429 ? 'Try again later.' : 'Check your details and try again.',
      );
    } finally {
      this.isLoading.set(false);
    }
  }

  /** Validates all signup fields, including privacy acceptance, returning overall validity. */
  private validateForm(): boolean {
    this.validateNameField();
    this.validateEmailField();
    this.validatePrivacyAcceptance();

    return !(this.nameError() || this.emailError() || this.privacyError());
  }

  /** Validates that the privacy policy has been accepted, setting `privacyError` otherwise. */
  private validatePrivacyAcceptance(): void {
    this.privacyError.set(
      this.acceptedPrivacy ? '' : 'Please confirm that you have read the privacy policy.',
    );
  }

  /** Basic "local@domain.tld" shape check used by signup email validation. */
  private isValidEmail(email: string): boolean {
    return /^[^\s@]+@[^\s@]+\.[a-zA-Z]{2,}$/.test(email.trim());
  }

  /** Clears all form error and success signals. */
  clearErrors(): void {
    this.nameError.set('');
    this.emailError.set('');
    this.privacyError.set('');
    this.successMessage.set('');
  }

  /** Clears the name field error. */
  clearNameError(): void {
    this.nameError.set('');
  }

  /** Clears the email field error. */
  clearEmailError(): void {
    this.emailError.set('');
  }

  /** Clears the privacy-policy acceptance error. */
  clearPrivacyError(): void {
    this.privacyError.set('');
  }
}
