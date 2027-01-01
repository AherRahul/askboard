/**
 * Vitest setup: jest-dom's matchers (toBeInTheDocument, toHaveTextContent...) and a clean DOM after
 * each test.
 */
import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(() => cleanup());
