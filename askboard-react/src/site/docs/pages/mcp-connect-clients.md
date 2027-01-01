---
title: 'Connect Claude, ChatGPT, Gemini and CLIs'
navTitle: 'Connect a client'
description: 'Hook an AI client up to your workspace in a few minutes. Browser-based apps sign in to Askboard, while command-line tools and scripts send a personal API key.'
group: 'AI connectors (MCP)'
order: 3
updated: '2026-12-26'
---

A client can reach your workspace in one of two ways. Claude, ChatGPT and Gemini open an Askboard sign-in page in your browser, where you approve them. Claude Code, the Gemini CLI, scripts and your own agents skip that page and send a personal API key with each request instead. The **Setup** section of the AI connectors settings repeats these steps with your server's address already in place.

## Before you start

- An admin has to switch AI connectors on for the workspace first, as described in [Turn on and set the policy](/docs/mcp-setup).
- **Connect AI Clients** must be one of your role's permissions.
- Get your workspace's MCP server URL: open **Settings** > **AI connectors (MCP)**, pick **Setup** in the section list, and copy **MCP server URL** from the **Connect an AI client** card. The URL is your workspace's own address with /mcp on the end, so a client connected to it can only reach that one workspace.

The examples on this page use an invented workspace called juniper-market, whose URL is `https://juniper-market.example.com/mcp`. Swap in your own URL, and replace `aidv_pat_YOUR_KEY` with your key.

## Claude (web and desktop)

```steps
## Add a custom connector
In Claude, go to **Settings** > **Connectors** > **Add custom connector**. Enter the MCP server URL there and save it.

## Connect and sign in
Choose **Connect**. Askboard opens a page headed "Connect Claude to" followed by your workspace's name. Sign in if asked, then pick the **Access** level and the **Toolsets** Claude may use. Prove it's you with the code from your authenticator app; if you don't use two-step sign-in, pick **Email me a code** instead and type in the six digits you receive. Then choose **Allow access**. You'll see "Connected. You can go back to Claude." and land back in Claude.

## Use it
Start a chat and ask Claude about your data. Some Claude settings make it check with you the first time it uses an Askboard tool.
```

> [!NOTE]
> Only one Claude account can be linked to your Askboard account at a time. If the sign-in page tells you your account is already linked to a different Claude account, remove that link first, as explained in [Connected AI clients](/docs/mcp-keys#connected-ai-clients).

## ChatGPT

```steps
## Turn on developer mode
In ChatGPT, go to **Settings** > **Apps & Connectors** > **Advanced** and switch on **Developer mode**.

## Create the connector
Add a new connector that uses the MCP server URL with OAuth authentication. When ChatGPT prompts you, sign in to Askboard, pick what it may use, confirm with the code, and choose **Allow access**.
```

Your ChatGPT plan decides which of the tools that make changes ChatGPT will let you use.

## Gemini and Gemini Enterprise

- **Gemini app**: eligible personal accounts can add a custom connected app pointing at the MCP server URL, then sign in to Askboard when prompted.
- **Gemini Enterprise**: an Askboard admin first creates a client ID and secret under **OAuth clients**. A Google Workspace admin then uses them to add a custom MCP connection. The steps are in [OAuth clients (Gemini Enterprise)](/docs/mcp-setup#oauth-clients-gemini-enterprise).

## Claude Code

````steps
## Create a personal API key
Open the AI connectors settings, pick **Personal keys and clients** in the section list and choose **New key**. Give it a name such as "Claude Code on my laptop", pick its access and toolsets, confirm with the code, and choose **Create key**. Copy the key straight away, because you'll only see it once. The same dialog also shows the command below with your key filled in. More in [Personal API keys and connections](/docs/mcp-keys).

## Add the server
In a terminal, run the command below after replacing the example URL and key with yours:

```bash
claude mcp add --transport http askboard https://juniper-market.example.com/mcp \
  --header "Authorization: Bearer aidv_pat_YOUR_KEY"
```

Here askboard is just a name on your machine, so pick any name you like.

## Check it
Open Claude Code and type /mcp. askboard should show as connected. Next, ask "Who am I in Askboard?" and you'll see it call whoami.
````

> [!NOTE]
> When **Let CLI and desktop apps sign in** is on (the default, unless an admin switched it off), you can leave the header off and let Claude Code send you to a browser sign-in when it asks. Bear in mind that a signed-in Claude Code takes up your one Claude account. If you also use Claude on the web or the desktop app, give Claude Code a personal API key instead.

## Gemini CLI

First create a personal API key the same way. Then add the following to ~/.gemini/settings.json, or to .gemini/settings.json inside a project:

```json
{
  "mcpServers": {
    "askboard": {
      "httpUrl": "https://juniper-market.example.com/mcp",
      "headers": {
        "Authorization": "Bearer aidv_pat_YOUR_KEY"
      }
    }
  }
}
```

After a restart of the Gemini CLI, /mcp lists the Askboard tools.

## Other clients and your own agents

Anything that speaks MCP over Streamable HTTP can connect. Give it the MCP server URL and have it send an `Authorization: Bearer` header carrying a personal API key. If your client uses OAuth sign-in instead, and its redirect goes somewhere other than Claude, ChatGPT or Gemini, an admin must put its host in **Extra allowed client hosts** for your workspace.

### Try it with the MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

Pick Streamable HTTP, type in the URL, add an Authorization header containing your key, and connect. The Inspector then shows every tool, prompt and resource your key gives access to.

### Check it works

The command below calls whoami with no client in between. Use it when a client refuses to connect and you want to know whether the key is the problem:

```bash
curl -s https://juniper-market.example.com/mcp \
  -H "Authorization: Bearer aidv_pat_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "MCP-Protocol-Version: 2025-11-25" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"whoami","arguments":{}}}'
```

In the reply you'll find your name, workspace, time zone and roles, plus details of the connection: its access level, its toolsets and when it expires. If the call is refused, make sure the key is still valid (not expired, not revoked) and that AI connectors are switched on. [Troubleshooting](/docs/troubleshooting) has more.

## First things to ask

Six ready-made prompts come with Askboard, and most clients show them in a prompt or slash-command menu: **Answer a data question**, **Explore a dataset**, **Build a board**, **Choose charts**, **Document a dataset** and **Schedule a digest**. You'll only see a prompt if your connection has every tool it uses. You can also simply ask in your own words:

- "Which datasets do I have in Askboard? What does Orders contain?"
- "Chart the margin for each product category and tell me which one is highest."
- "Make a board of monthly revenue split by region, with a filter for region."

```cards
[API keys and connections](/docs/mcp-keys): Make keys, trim what they can do, revoke them.
[Tools and prompts reference](/docs/mcp-tools): Every tool a client can call.
```
