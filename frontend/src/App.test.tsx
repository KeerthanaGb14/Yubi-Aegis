import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import App from './App';

describe('Yubi Aegis dashboard', () => {
  it('renders the application brand and core workspace navigation', () => {
    render(<App />);

    expect(screen.getByText('YUBI AEGIS', { selector: '.brand b' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Overview/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Simulation lab/ })).toBeInTheDocument();
  });
});
