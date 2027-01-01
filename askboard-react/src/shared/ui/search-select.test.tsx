import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { SearchSelect } from './search-select';

const OPTIONS = [
  { value: 'EUR', label: 'EUR (€ - Euro)', keywords: 'Euro €' },
  { value: 'INR', label: 'INR (₹ - Indian Rupee)', keywords: 'Indian Rupee ₹' },
  { value: 'PKR', label: 'PKR (₨ - Pakistani Rupee)', keywords: 'Pakistani Rupee ₨' },
  { value: 'USD', label: 'USD ($ - US Dollar)', keywords: 'US Dollar $' }
];

function Picker({ onPick }: { onPick: (value: string) => void }) {
  const [value, setValue] = useState('USD');
  return (
    <SearchSelect
      id="currency"
      value={value}
      options={OPTIONS}
      onChange={(next) => {
        setValue(next);
        onPick(next);
      }}
      searchPlaceholder="Search currencies..."
      aria-label="Currency"
    />
  );
}

const open = (): void => {
  fireEvent.click(screen.getByRole('combobox', { name: 'Currency' }));
};

describe('SearchSelect', () => {
  it('shows the picked option and lists every option when opened', () => {
    render(<Picker onPick={() => undefined} />);
    expect(screen.getByRole('combobox', { name: 'Currency' })).toHaveTextContent(/^USD/);
    open();
    expect(screen.getAllByRole('option')).toHaveLength(4);
    expect(screen.getByRole('option', { name: /^USD / })).toHaveAttribute('aria-selected', 'true');
  });

  it('filters as the person types and picks with Enter', () => {
    const onPick = vi.fn();
    render(<Picker onPick={onPick} />);
    open();
    const search = screen.getByRole('searchbox', { name: 'Search currencies' });
    fireEvent.change(search, { target: { value: 'rupee' } });
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'INR (₹ - Indian Rupee)',
      'PKR (₨ - Pakistani Rupee)'
    ]);
    fireEvent.keyDown(search, { key: 'ArrowDown' });
    fireEvent.keyDown(search, { key: 'Enter' });
    expect(onPick).toHaveBeenCalledWith('PKR');
    expect(screen.getByRole('combobox', { name: 'Currency' })).toHaveTextContent(/^PKR/);
  });

  it('picks with a click and says when nothing matches', () => {
    const onPick = vi.fn();
    render(<Picker onPick={onPick} />);
    open();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'zzz' } });
    expect(screen.queryAllByRole('option')).toHaveLength(0);
    expect(screen.getByText('Nothing matches.')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'euro' } });
    fireEvent.click(screen.getByRole('option', { name: /^EUR / }));
    expect(onPick).toHaveBeenCalledWith('EUR');
  });
});
