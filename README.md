# Web User Portal

A secure self-service portal for the customers and suppliers of Fibersoft ERP, served at **`/portal`** under your own name, logo and colours.

## What customers can do
- Dashboard with open orders, deliveries, outstanding amount and charts
- See their orders, deliveries, invoices, quotations and payments (only their own)
- Track each order step by step, open related documents, print / download PDF
- Account statement (ledger) with running balance, download as PDF or Excel
- Browse products, add to cart, place orders (saved as **draft** for your team to approve)
- Message your team about any document, with file attachments
- Notifications by portal and email, profile and password change

## What suppliers can do
- See purchase orders, receipts, invoices and payments
- Accept, reject or request changes to a purchase order, and give a delivery date
- Send quotations against your requests for quotation
- Account statement, messages and notifications

## Install
```bash
cd ~/frappe-bench
bench get-app https://github.com/<your-account>/web_user_portal
bench --site <your-site> install-app web_user_portal
bench --site <your-site> migrate
bench build --app web_user_portal
bench restart
bench --site <your-site> clear-cache
```

## Update (no reinstall needed)
```bash
cd ~/frappe-bench/apps/web_user_portal && git pull
cd ~/frappe-bench
bench --site <your-site> migrate
bench build --app web_user_portal
bench restart
bench --site <your-site> clear-cache
```

## Setup
1. Open **Web Portal Settings**: set the portal name, logo, colours, support email and phone, and switch on the customer and/or supplier portal.
2. In the **Documents** tab, tick which documents are shared, and with whom. Click a row to choose exactly which fields are shown and give statuses friendly names.
3. Create the customer/supplier login: a **User** with User Type **Website User**, then a **Web Portal User** that links that user to the Customer and/or Supplier (or use **Create from Contacts** in the list).
4. Click **Send password link** on the Web Portal User. The person can now sign in at `https://<your-site>/portal`.
5. Optional: give users a **Web Portal Role** (Account Owner, Purchase Manager, Accounts Manager, General User) to limit what they see.
6. Recommended: in System Settings tick **Disable Standard Email Footer** so portal emails carry only your branding.

## Security
- Every query is filtered on the server by the signed-in user's own Customer/Supplier. The browser never chooses the account.
- A record that belongs to someone else gives exactly the same answer as one that does not exist.
- Only the fields you tick are ever sent. Values are sent as plain text.
- Drafts are hidden unless created by the same account; cancelled documents are hidden unless switched on.
- Files on documents are private unless you switch on sharing; direct staff messages to one person are visible only to that person.
- Logins, document views, downloads, orders and responses are written to **Web Portal Activity**.

## Tests
```bash
bench --site <test-site> run-tests --app web_user_portal
```

## License
MIT
