# Zorays Solar quotation workflow

## Native Excel delivery

On the quoting Windows workstation, make a private working copy of Quote.xlsb. Import Delivery.bas in the VBA editor and assign DeliverSelectedQuote to a button on the customer-facing output sheet. In Windows set the user environment variable ZORAYS_QUOTES_FOLDER to the existing Quotes directory used by Google Drive for desktop. Restart Excel after changing the variable. Use classic Outlook with the intended sending account and its default new-message signature configured.

Paste the enquiry into Parse!A1 and use the original parse button. Check the reference and recipient, select the matching system-type quotation tab, and review it. The delivery button recalculates the workbook, checks visible cells in that sheet's print area, saves the branded PDF, displays an Outlook draft, inserts the introduction ahead of its existing signature and attaches the PDF. It opens the recipient's WhatsApp Web chat with the quotation reference. WhatsApp file attachment is manual. Drive for desktop handles synchronization; local file creation alone does not confirm cloud upload.

A reference and output sheet identify the exported PDF. For a changed quotation, use a new revision reference. If Outlook or WhatsApp fails after export, use the existing PDF for that delivery. Validate one internal test enquiry before client use. This module uses the interactive desktop session, the current Outlook account and Excel's original print layouts. The workbook, credentials and client records belong outside the source repository.

## Adjustable scenarios

scenarios.py exposes an interval-based outage model, per-line gross margin and discount, and annual cash-flow NPV. It is independent of the existing VBA formulas until connected by a host. Define essential-load and PV profiles on the same time base. Use equipment-specific operating limits and island-mode ratings. Supply pre-loss PV and an aggregate PR, or net AC PV and PR of one. A result reaching the final interval is a lower bound. Save the profile, timestep, assumptions and result with the quote revision.

For nominal PKR NPV record the dated SBP series, tenor, yield, approved spread and annual net cash flows. Cash flows should distinguish avoided imports, export credits, operating costs and replacements. Quote discount and financial discount rate are separate inputs. Preserve original item-specific tax and rounding rules until their replacements are approved. The generic pricing helper applies a discount before line tax; use the workbook's authorized tax basis for each line.

## Business context and live rates

The proposed hosted integration should store approved Zorays Solar quoting rules and Solar Trade Hub catalog mappings in private, versioned records. Each keyword rule should name the field, affected BOQ line, rate source, priority and effective period. Keep matches visible on the internal quote review. Resolve competing matches before issue. AI can extract requests and suggest compatible catalog candidates; customer prices and totals must come from the selected offer and deterministic rules. Preserve SKU, unit, price basis, source time and approved overrides with each issued revision.

The project has no automatic access to ChatGPT account history. Import only relevant, approved business examples. Keep quote records, workbook copies, customer details, API keys, supplier terms and margins out of public GitHub. Hosted catalog retrieval, cloud upload confirmation, SBP data ingestion and the private AI knowledge store are pending integrations.

## Biz Daily live refresh on Excel for Windows

Replace the existing QuoteDelivery module with the updated Delivery.bas. In Windows user environment variables set BIZ_DAILY_API_KEY to the Biz Daily catalog credential and restart Excel. On the no-net hybrid worksheet run RefreshLatestRates from Alt+F8. The first successful download lists the complete paged catalog and creates three mapping rows for the current module, inverter and battery. Match the Excel descriptions to the exact catalog products and copy their product IDs to column B of BizDailyMapping. In column C enter piece for a per-item reference rate, or watt for a module price quoted per watt. Verify the model, capacity, warranty and price basis when mapping; an equipment size unit alone does not identify the rate basis.

Run RefreshLatestRates again to update the visible quote before review. Save the workbook to retain mappings. On this layout DeliverSelectedQuote fetches again before export and aborts on a failed fetch or missing mapping. Other layouts prompt before exporting workbook rates. Rate changes update the selected shared Calculations cost cells, so sheets linked to those cells will recalculate as well. Keep an original workbook copy for comparison. BizDailyCatalog shows provider timestamps when supplied and the local retrieval time. Catalog reference prices can differ from confirmed vendor offers. Windows PowerShell and network access to the Biz Daily API are required.

## AI product selection from a pasted enquiry

Place quote_ai.py in the same local folder as the master Quote.xlsb, install Python 3.10+ with the Windows py launcher, and replace the existing QuoteDelivery module with Delivery.bas. In Excel assign the master workbook's Parse button to ParseQuoteWithAI. Leave ParseLeadForm in the VBA project; the new button invokes it for the original input and reference logic.

Set BIZ_DAILY_API_KEY. For local Ollama set OLLAMA_MODEL to the exact installed model name; OLLAMA_HOST defaults to http://localhost:11434. For Ollama cloud set OLLAMA_HOST=https://ollama.com, OLLAMA_API_KEY and OLLAMA_MODEL. For OpenAI set QUOTE_AI_PROVIDER=openai and OPENAI_API_KEY, optionally OPENAI_MODEL. Restart Excel after setting user environment variables.

Paste the complete enquiry into Parse!A1. The macro opens the Python helper, extracts explicit product requirements, retrieves the paginated catalog, ranks candidates and asks the model to select catalog IDs. An unresolved match opens a numbered-free list with actual identifiers. The helper requests clarification for unknown price bases or missing equipment ratings. If an inverter's maximum supported PV input is missing from its structured record, confirm its datasheet value in watts. Separate alternative or mixed-model designs into separate quote options.

The macro saves a timestamped working copy alongside the master and runs its native form parser. Input!AA3:AK5 holds the selected IDs, SKUs, names, nameplate sizes, PKR cost per unit, price basis, rate date, quantity, PV input limit and original request. Both general hybrid sheets or both general on-grid sheets are connected to those cells. The first displayed sheet defaults to hybrid without net metering or on-grid with net metering; the paired layout can also be used. Vendor-specific, retail and agricultural layouts have separate formulas and are outside this adapter. For AI-selected equipment, the pre-tax selling rate is normalized catalog cost divided by Calculations!C1 (one minus margin). Existing line-total, tax and project-total formulas still apply. Workbook defaults supply unrequested components.

Use DeliverSelectedQuote on the working copy to refetch prices by the selected IDs before generating the PDF. Review the quote's design, compatibility and resulting selling rates before issue. System matching does not certify electrical compatibility. Starting every enquiry from the master avoids inheriting the previous client's AI selections. The AI does not set prices. The configured provider receives product-related enquiry text and candidate catalog specifications; API credentials stay in Windows environment variables.
