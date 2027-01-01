/**
 * A settings section from a later phase (plan 00, 3.21: "Sections without a page yet open a placeholder").
 * An address that isn't a section shows "This section isn't available to you." in the frame (plan 07, 3.22).
 */
import { ReactElement } from 'react';
import { useParams } from 'react-router-dom';
import { ComingSoon } from '../shell/state-pages';
import SectionUnavailable from './section-unavailable';
import { sectionFor } from './settings-logic';

export default function SectionPlaceholder(): ReactElement {
  const section = sectionFor(useParams().section);
  if (!section) return <SectionUnavailable />;
  return <ComingSoon title={section.title} phase={section.phase} />;
}
