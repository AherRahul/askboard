/**
 * The two notes on each compare page (plan 12, 3.20): the trademark note under the sources, and the note under
 * the comparison table that says how fresh the other tool's facts are.
 */
import { PRODUCT_NAME } from '../../../shared/brand';

/** The trademark note, after the vendor's own trademark line ("Tableau is a trademark of Salesforce..."). */
export function trademarkNote(vendorMarks: string, vendor: string): string {
  return `${vendorMarks} ${PRODUCT_NAME} is not affiliated with ${vendor} or any other vendor named on this page. Prices and plans change: check each vendor's own pages before you decide.`;
}

/** The note under each comparison table, while the other tool's facts are not yet re-checked by us. */
export function factsNote(tool: string, checkedOn: string): string {
  return `Facts about ${tool} as published on ${checkedOn}; not yet re-checked by us. ${PRODUCT_NAME} prices are in rupees, before 18% GST.`;
}
