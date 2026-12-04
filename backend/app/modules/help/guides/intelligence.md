---
title: Intelligence
summary: The sales forecast and its scenarios, deal closing probability, shortfall actions that become tasks, cross-sell, competitors, comparison sheets, markets, target accounts and AI research briefs with sources.
roles: sales_manager, sales_rep, ceo, service_manager, purchasing_manager, super_admin
---
The **Intelligence** tab answers two questions: will we hit target, and where is the next sale? It holds the forecast, deal probabilities, shortfalls, cross-sell ideas, and what we know about competitors and markets.

![Sales forecast against target](img/intelligence-1.jpg)

## How to read the sales forecast
1. Open **Intelligence** > **Forecast**.
2. Choose the **Period** (Week, Month, Quarter or Year) and a date in **Period containing**.
3. Pick **View by** (for example Salesperson, Customer, Product line or Supplier), and narrow by **Company** and **Country** if needed.
4. The tiles show **Actual POs** so far, then three scenarios: **Worst case** (only likely deals, scaled down), **Most likely** and **Best case** (probabilities scaled up), next to the **Target**.
5. The table breaks the forecast down with a **Range** bar for each row, showing where the target falls between worst and best.

The forecast is Actual POs plus open deals and visit signals expected in the period, in PHP. **Forecast method and accuracy** shows how past forecasts compared with what actually happened.

## How to check a deal's chance of closing
1. Open **Intelligence** > **Closing probability**.
2. Search by number, title or customer, and filter by **Predicted PO** (Closing this month, this quarter, this year, or All open deals).
3. Each deal shows its **Stage**, **Value**, **Probability**, **Expected value**, **Predicted PO** date and **Why**: the factors behind the number.

Use it to decide which deals to push first. The probability is an estimate, not a promise.

![Shortfalls against target](img/intelligence-2.jpg)

## How to turn a shortfall into tasks
1. Open **Intelligence** > **Shortfalls** and choose the **Period**.
2. Each rep card shows **Target**, **Actual**, **Most likely** and **Forecast attainment**, with a badge saying how much they are short or that they are on track.
3. Under **Recommended actions**, the AI suggests what to do: **Push deal**, **Follow up quote** or **Cross-sell**. Untick any you do not want.
4. Click **Create tasks**. The tasks land in the rep's **Inbox & Tasks**.

If the AI is unsure, you see "Sent for review before tasks are created" and a manager checks them first. Running it twice for the same period does not duplicate tasks.

## How to act on cross-sell opportunities
1. Open **Intelligence** > **Cross-sell**.
2. Use **Filter by type** (Replacement, Conversion kits, Spare parts, Service contracts) and **Search**.
3. Read **Why** each customer is a candidate and the **Est. value**.
4. Click **Create opportunity** to add it to the sales pipeline.

## How to record competitor equipment
1. Open **Intelligence** > **Competitors**. The list shows competitor machines at customers and prospects, by brand and model.
2. Click **Record equipment**, choose the **Account type** (Existing customer or Prospect), the **Competitor**, **Model** and **Quantity**, and save.
3. To update an entry, click **Qty** to change the quantity, or **Remove** to mark it removed (with **Replaced by (optional)** if we replaced it).
4. Under **Visit intelligence**, click **Read for competitors** on a visit to record the equipment its notes mention. Completed visits are also read every evening.

Click a competitor's name for its **Installed units by model**, **Accounts**, **Pricing**, **Strengths**, **Weaknesses** and **Equipment performance**. To add a brand that is not listed yet, click **New competitor**.

## How to use comparison sheets
1. Open **Intelligence** > **Comparison**.
2. Choose **Our model** and a **Competitor model**.
3. The spec table marks which is **Better**, and the **AI summary** gives **Talking points** for the customer.

The specs are PLACEHOLDERS until JB Elite confirms the figures.

## How to read markets and target accounts
1. Open **Intelligence** > **Markets**. By country it shows our customers, prospects, competitor units, **Est. potential**, **Our share** and untapped potential.
2. Below, **Market trends** lists news (factory expansions, investments, new technologies) with its source; filter by **Kind**.
3. Open **Intelligence** > **Targets**. It ranks competitor accounts by installed units, age, recent changes, visit notes and market news, with a **Penetration plan** for each. Filter by **Competitor** and **Country**.

## How to write a research brief
1. Open **Intelligence** > **Briefs**.
2. Under **Write a brief**, choose the **Brief type** (Competitor, Market or Target accounts) and the **Country** or **Competitor**.
3. Click **Write brief**.
4. Read the brief. Every statement links to its source record under **Sources**, so you can check it.

If the AI is not confident enough, the brief waits for a Sales Manager to review it in the AI review queue before it is published.

## What the statuses mean
| Status | Meaning |
|---|---|
| On track | Rep's most likely forecast meets the target |
| Short | Forecast below target by the amount shown |
| Recorded | Competitor equipment saved |
| In review | Waiting for a manager to check (AI-read or low-confidence entries) |
| Rejected | A manager turned the entry down |
| Removed | Competitor equipment no longer at the account |
| Prospect | Account is not yet a customer |

## FAQ
### Why are the worst and best cases so far apart?
They show the realistic spread. Worst counts only likely deals, scaled down; best scales probabilities up. Plan on most likely and watch the range.

### Why does the forecast show no target?
Targets apply to company and rep views. Sales targets are PLACEHOLDER rules until the client confirms them.

### Why did my shortfall tasks not appear?
They may be waiting for a manager's review, or were already created for this period.

### Can I trust what a brief says?
Check the **Sources**. Each statement links to the record it came from. Treat it as research, not a decision.

### Why can't I record competitors or create tasks?
You may have view-only access to Intelligence. Ask your Sales Manager.

## Who to ask
Your Sales Manager for forecasts, targets, shortfall tasks and brief reviews. For system problems, your super admin or Bloom DevLabs support.
