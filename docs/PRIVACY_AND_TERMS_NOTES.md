<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Privacy and terms notes for MVP

This document is not legal advice. It lists what must be reviewed and converted into a real privacy policy and terms before public production launch.

## Data collected

The system may collect and store:

- Telegram ID;
- Telegram username;
- first name and last name from Telegram;
- name entered for the birth profile;
- birth date;
- birth time;
- birth city;
- timezone/coordinates when available;
- child-related profile data when users request child reports;
- selected products;
- orders and payment metadata;
- generated report text;
- generated HTML/PDF report files;
- admin audit logs;
- AI generation metadata, token usage, quality warnings/errors.

## Why data is used

Data is used to:

- create a personalized astrology-style report;
- process test/sandbox or live payments after validation;
- deliver PDF reports;
- support users;
- maintain audit logs and diagnose errors.

## Data deletion

The Telegram command `/delete_my_data` directs the user to the configured support contact. After verifying a request, the operator can anonymize the customer in the closed admin panel. This revokes access to existing web orders, clears profile and report content, removes the server PDF and HTML, and prevents a later payment notification from regenerating a report. Order totals and payment states are retained for reconciliation.

Before public launch, document how the operator verifies a request and handles retained data:

- deletion/anonymization of users;
- deletion/anonymization of birth profiles;
- report deletion;
- payment/order retention requirements;
- backup retention and deletion limitations;
- admin audit log retention.

## Privacy policy content to add

- controller/company identity;
- contact details;
- categories of personal data;
- legal basis;
- retention period;
- processors/subprocessors;
- cross-border transfers if AI/payment providers are used;
- user rights;
- data deletion request process;
- child data handling rules;
- security measures.

## Terms content to add

- service description;
- payment/refund terms;
- digital product delivery terms;
- disclaimers;
- support terms;
- limitation of liability;
- acceptable use;
- account/data deletion process.

## Disclaimers to include

- Astrology reports are for self-reflection/entertainment and are not professional advice.
- Finance sections do not provide financial guarantees or investment advice.
- Health-related advice is not provided; users should consult professionals for medical issues.
- Child reports must be read as supportive reflection, not diagnosis or labeling.
