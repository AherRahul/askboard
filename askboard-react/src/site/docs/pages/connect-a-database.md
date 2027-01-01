---
title: 'Connect a database'
navTitle: 'Connect a database'
description: 'Set up read access to your database or warehouse one time. From then on, anyone whose role allows it can explore it, build datasets on it and chart it.'
group: 'Bring in data'
order: 1
updated: '2026-12-26'
---

Askboard reads from a database or a data warehouse through a connection. You create the connection one time, on the **Sources** page. From then on, anyone whose role permits it can query the data in the SQL editor and build datasets and charts from it.

## Supported databases

| Database             | Default port               | What to have ready                                                                                                                                                               |
| -------------------- | -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| PostgreSQL           | 5432                       | Host and port, the database, a user name and its password. Encryption can be turned on if you want it.                                                                           |
| MySQL                | 3306                       | Host and port, the database, a user name and its password. Encryption can be turned on if you want it.                                                                           |
| MariaDB              | 3306                       | Host and port, the database, a user name and its password. Encryption can be turned on if you want it.                                                                           |
| Microsoft SQL Server | 1433                       | Host and port, the database, a user name and its password. Encryption can be turned on if you want it.                                                                           |
| Oracle Database      | 1521 (2484 when encrypted) | Host and port, the **Service name**, a user name and its password.                                                                                                               |
| MongoDB              | 27017                      | A connection string (mongodb:// or mongodb+srv://), or host and port with a user name, password and auth database. Then the database, and the collections if you want only some. |
| Snowflake            | Not used                   | The **Account identifier**, the database and a user name. Sign-in is by key pair, password or programmatic access token. Warehouse, role and schema can be left out.             |
| Google BigQuery      | Not used                   | The **Project ID** plus a **Service account key (JSON)**. You may also set a default dataset, a location and a limit on how much one query can bill.                             |
| Amazon Redshift      | 5439                       | The cluster endpoint (as host) and port, the database, a user name and its password. Encryption can be turned on if you want it.                                                 |
| Amazon Athena        | Not used                   | The **AWS region**; the **Access key ID** and **Secret access key** of an IAM user; and somewhere to store query results, unless a workgroup sets that. Database is optional.    |
| ClickHouse           | 8123 (8443 when encrypted) | Host and port, the database, a user name and its password. Encryption can be turned on if you want it.                                                                           |
| SQLite               | Not used                   | No connection form: upload the database file itself, as described in [Upload a file](/docs/upload-a-file).                                                                       |

An empty **Port** means the default port listed above. MongoDB is the one database that isn't queried live: Askboard copies it on a schedule, as [MongoDB](#mongodb) below explains. Files work as well (CSV, Excel, JSON and Parquet), as explained in [Upload a file](/docs/upload-a-file).

The picker has two more groups. Under **Apps & spreadsheets** you'll find TallyPrime, Google Sheets, Excel in OneDrive or SharePoint, Google Forms and Tally forms (tally.so). Askboard keeps a copy of each and refreshes it on the schedule you choose, as [Google Sheets, Excel and Tally](/docs/google-sheets-excel-tally) explains. Under **For Ask AI**, **Documents** opens a dialog for adding PDF, text and Markdown files that Ask AI answers questions from. Those files aren't used in charts or boards, and they're listed on the **Documents** tab of the **Sources** page.

## Before you connect

```steps
## Set up a read-only login
Create a separate database user just for Askboard, with read access to the schemas you plan to analyze and nothing more. Analysis has no reason to change data, and a read-only login makes sure it never does. The form for each database gives the same advice for that engine, for instance a login in the db_datareader role on SQL Server.

## Let Askboard reach the database
Askboard reaches the host you enter across the network. When a firewall protects the database, open the database's port to connections coming from Askboard.
```

> [!WARNING]
> Askboard refuses hosts on private or internal networks, localhost, 10.x.x.x and 192.168.x.x included, unless whoever runs your Askboard installation has allowed them. Enter the database's public host name instead.

## Snowflake, BigQuery and Athena

All three are services run by their vendors, so the forms don't ask for a host, a port or encryption. Each one signs in with credentials made only for Askboard.

### Snowflake

Fill in the **Account identifier**, which looks like myorg-myaccount. In Snowflake you'll find it by clicking your name in the lower left corner, then **Account**, then **View account details**. You can also paste the account URL. Under **Sign in with**, the safest option is **Key pair (recommended)**. Create a Snowflake user for Askboard, give it an RSA_PUBLIC_KEY, and copy the matching private key (the .p8 file) into **Private key**, adding the passphrase if there is one. **Password** and **Programmatic access token** work too, though Snowflake is retiring sign-in by password alone. The user's role should only be able to read: SELECT on the tables, and USAGE on the schemas, database and warehouse.

### Google BigQuery

Set up a service account and grant it two roles, BigQuery Data Viewer and BigQuery Job User. Generate a JSON key for the account and paste all of it into **Service account key (JSON)**. Because BigQuery charges for each query, think about setting **Most a query may bill (optional) (GB)**. Any query that would scan beyond that amount is rejected before it starts.

### Amazon Athena

Make an IAM user for Askboard with permission to read the Glue catalog, run Athena queries, read the data in S3 and write to the place where query results go. Give Askboard that user's long-term access key (it begins with AKIA). Temporary keys, which begin with ASIA, die when they expire. **Query results location** can stay blank when the workgroup entered in **Workgroup (optional)** already sets one.

## MongoDB

MongoDB doesn't speak SQL, so Askboard doesn't query it live. It copies each collection into a table of its own, on the schedule set under **Keep it up to date** (every hour unless you pick another), and the SQL editor, datasets, charts and Ask AI read that copy. **Update now** on the connection makes a fresh copy straight away. If an update fails, the last good copy stays in place and the connection's card says why.

### What the form asks for

- **Connect with**: **A connection string** (the default) or **Host and port**.
- **Connection string**: the one that starts with mongodb:// or mongodb+srv://, such as the string Atlas shows under **Connect**. It's stored encrypted, password and all. Options that point to files on a server (tlsCAFile and the like) aren't accepted, and neither are sign-ins that don't use a user name and password, such as X.509 certificates or AWS IAM.
- **Host**, **Port**, **Username**, **Password** and **Auth database**, when you pick **Host and port**. An empty **Port** means 27017, and an empty **Auth database** means admin. **Encrypt the connection (TLS)** offers **No**, **Yes** and **Yes, without checking the certificate**. A connection string carries its own TLS setting instead, and mongodb+srv:// addresses use TLS unless the string turns it off.
- **Database**: the database whose collections are copied.
- **Collections**: leave it empty for all of them, or list the ones you want with commas between.
- **Documents read for column types**: how many of each collection's newest documents decide its columns. It's 1,000 unless you change it, from 100 to 100,000.

Connect with a login that has the read role on this one database and no other roles. **Test connection** checks the address, reaches the server, signs in, checks that the login can read the database and lists the collections it will copy. It warns you when the login could also change data, or when the server asks for no login at all. Askboard only ever reads: it lists collections, counts their documents and finds them, and sends nothing that writes.

### How documents become tables

| In MongoDB                                | In the table                                                        |
| ----------------------------------------- | ------------------------------------------------------------------- |
| A nested field, such as customer.city     | A column of its own, customer_city, up to five levels deep          |
| A list, such as tags                      | JSON text, for example ["billing","urgent"]                         |
| _id                                       | Text (an ObjectId as its 24 characters)                             |
| A date                                    | A timestamp, in UTC as MongoDB stores it                            |
| A Decimal128 number                       | A decimal number                                                    |
| A field holding different kinds of values | Text, except that whole numbers mixed with decimals become decimals |

A field that a document doesn't have is left empty in its row. A field that none of the documents read for column types has isn't copied, so raise **Documents read for column types** when rare fields matter. A later document whose value doesn't fit its column widens the column the same way, so no value is lost.

### Big collections

One update copies at most 1,000,000 documents of each collection, the newest first, and reads for 20 minutes at most in all. Smaller collections go first, and the time they leave passes on to the larger ones. When a collection is cut short, the connection's card says so in amber, naming the collection and how many of its documents were copied. Whoever runs your Askboard installation can change both limits.

> [!NOTE]
> Hosts on private networks are refused for MongoDB as they are for every database, unless your installation allows them. The check covers every host in a connection string and every server a mongodb+srv:// address leads to.

## Add a connection

```steps
## Go to Sources
Select **Sources** in the sidebar and then **Add source**.

## Pick the type
In the **Add a source** dialog, types are grouped as **For Ask AI**, **Apps & spreadsheets**, relational databases, document databases, cloud data warehouses, query engines, analytical databases and files. To find one faster, type in **Search sources…**.

## Fill in the form
Choose a **Name** that people on your team will know, for example Production DB, and complete the fields the form shows. On a server that has a host, tick **Encrypt the connection (SSL/TLS)** when the database requires encryption (most hosted ones do), then choose the **SSL mode**.

## Test, then connect
Select **Test connection**. Askboard works through the address, reaching the server, encryption, signing in, opening the database and reading the schema. If any step fails, it names that step and gives the reason. You're also warned when the login is able to change data. Once the test passes, select **Connect**.
```

You'll see the new connection on the **Sources** page. From there, build a [dataset](/docs/datasets) on one of its tables, or start querying it right away in the [SQL editor](/docs/sql-lab).

## Connection options

Under the main fields sits an **Advanced** area with four sections. Most connections can ignore it.

### SQL editor

| Option                       | What it does                                                                                                                                       |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Available in the SQL editor  | Puts the connection in the database picker in the SQL editor. On by default. The three options below it only show while this is on.                |
| Allow CREATE TABLE AS        | The SQL editor may run CREATE TABLE AS statements here.                                                                                            |
| Allow CREATE VIEW AS         | The SQL editor may run CREATE VIEW AS statements here.                                                                                             |
| Allow DDL and DML            | The SQL editor may run statements that modify data or the schema. Off by default. Keep it off on a connection meant only for reading and analysis. |
| Estimate query cost          | Requests a cost estimate from engines that can give one.                                                                                           |
| Allow exploring its datasets | Datasets on this connection can be explored by members.                                                                                            |
| No automatic data previews   | Preview queries never run by themselves in the SQL editor. Useful where each query is billed.                                                      |
| Expand rows in schemas       | Displays fuller row and schema details.                                                                                                            |

### Performance

| Option                           | What it does                                                                                           |
| -------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Chart cache timeout              | Seconds to keep a chart's answer from this connection. 0 keeps it forever, and -1 turns the cache off. |
| Schema cache timeout             | Seconds to keep the schema list. Left empty, it's kept forever.                                        |
| Table cache timeout              | Seconds to keep the table list. Left empty, it's kept forever.                                         |
| Run queries asynchronously       | Hands queries to background workers, if your installation has them.                                    |
| Stop queries when the tab closes | Closing the browser window cancels the query that was running in it, on engines that allow this.       |

### Security and other settings

Under **Security** you'll find **Secure extra** (more connection settings in JSON, kept encrypted), **Impersonate the signed-in member** (only on engines that support it) and **Accept file uploads**. Under **Other** are the driver parameters (**Metadata parameters** and **Engine parameters**) and the engine **Version**, for the cases where it matters.

## Edit, test or remove a connection

On the **Sources** page, every connection shows a status (**CONNECTED**, **ERROR** or **NOT TESTED**), its engine, the number of datasets using it, its creation date and the time of its last test. Use the cards at the top to see all **Connections**, only **Servers & warehouses** (MongoDB counts here), only **Apps & files**, or only the ones that **Need attention**. The list can be searched, sorted, shown as a grid or a list, and saved with **Export CSV**.

Every connection carries **Test connection**, **Duplicate**, **Edit** and **Delete** buttons. Anybody who can open the page may run a test. Duplicating, editing and deleting require the right to manage sources.

### Deleting a connection that's in use

When datasets still depend on the connection, the delete dialog names them, and you must type the connection's name to go ahead. The datasets hold on to their data, but their charts can't refresh until they're attached to a connection again. Any queries in the Query library that use the connection are deleted along with it, and the dialog shows how many.

## How credentials are protected

- Askboard encrypts passwords, keys and tokens before saving them, and never returns them to the browser.
- While you edit a connection, any stored secret displays **Leave blank to keep the saved one**. Leave the field empty to keep it, or enter a new value to replace it.
- If an access rule applies to someone on a connection, the SQL and Python editors won't run direct queries on it for that person. See [Access rules](/docs/row-and-column-security).

```cards
[Create a dataset](/docs/datasets): Make a table or a query ready for charts.
[Explore in the SQL editor](/docs/sql-lab): Look through the schema and try a first query.
```
