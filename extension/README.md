# JobScope Chrome capture

The extension is a local, unpacked Manifest V3 extension. It is not published in the Chrome Web Store.

1. Make sure JobScope v1.13 or later is installed; start the server on port 8000. On Windows double-click **Start JobScope.cmd** or run `.\.venv\Scripts\python.exe main.py`.
2. Open Chrome and navigate to `chrome://extensions`.
3. Turn on Developer mode, then click Load unpacked.
4. Choose **C:\Dev\JobScope\extension** (the folder containing manifest.json).
5. Click Chrome's Extensions puzzle icon, find JobScope and pin it.
6. Open a public, individual job description. Click the JobScope icon in the toolbar.
7. The popup pre-fills company, title, location, deadline and work term. Review the fields, choose a status, add notes and click Add to tracker. The page stays open, a green check appears and the button changes to In your tracker. On reopening the same posting, existing notes and status are loaded and you can explicitly save changes. Open full analysis transfers your unsaved edits to a draft in the dashboard; Open dashboard opens the application tracker. No application is ever submitted automatically.

If the site is not recognized, select the posting's description text and click again. Do not capture logins, application forms, résumé pages, emails, or private information. The extension does not access cookies, form values, passwords, or browsing history. It has only activeTab, scripting, and local JobScope host permissions. If a capture fails because the server is not running, start it and retry. Capture tokens are temporary, random, single-use and expire in 10 minutes; no job is saved until you explicitly choose Add to tracker or Save opportunity. AI mode remains disabled for automatic extension analysis; it may be enabled after review.

When you upgrade an already-loaded extension, go back to chrome://extensions and click Reload on the JobScope card.

Official references: [activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab), [user-initiated script injection](https://developer.chrome.com/docs/extensions/get-started/tutorial/scripts-activetab), [host permissions](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests).

[Chrome popup documentation](https://developer.chrome.com/docs/extensions/develop/ui/add-popup). The popup closes when you click away; unsaved edits are temporary.
