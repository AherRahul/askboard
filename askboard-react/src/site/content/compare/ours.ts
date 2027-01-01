/**
 * Our side of every comparison, written once so the six compare pages describe this build the same way.
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import {
  APPS,
  CHART_TYPE_COUNT,
  DATABASE_COUNT,
  INSIGHT_AI_PROVIDER,
  listText,
  PYTHON_PACKAGES,
  TRIAL_DAYS
} from '../facts';
import { PRICES, priceText } from '../prices';

export const OURS = {
  pricing: `One plan for the organization with ${priceText(PRICES.teamMembers)} members included at ${priceText(PRICES.teamMonthly)} a month; each extra member ${priceText(PRICES.extraMember)} a month. ${TRIAL_DAYS}-day free trial.`,
  ai: `Ask AI for every member, on your organization's own ${INSIGHT_AI_PROVIDER} key, with the SQL behind every answer.`,
  rls: 'Row and column rules bind every person they cover, in charts, boards, downloads, AI answers and AI clients.',
  sqlPython: `SQL and Python editors (${listText(PYTHON_PACKAGES.slice(0, 4))} and more) in the browser, on the same permissions.`,
  mcp: 'A built-in MCP server: Claude, ChatGPT and Gemini work in your workspace as the signed-in member, inside the toolsets and access level an admin sets.',
  runs: 'In the browser, nothing to install.',
  building: `${CHART_TYPE_COUNT} chart types and boards, made in the browser by hand or from a plain-English request.`,
  sources: `${DATABASE_COUNT} databases and warehouses, from PostgreSQL to Snowflake and BigQuery, plus file uploads and synced copies of ${APPS.length} apps, among them Google Sheets, Excel and TallyPrime.`,
  name: PRODUCT_NAME
};
