# Room temperature from a Nest thermostat

NightOwl can show the temperature a Nest thermostat measures: next to the skin temperature on Live, and as a range for each night. This is optional and off until you set it up.

Status: **written from Google's own pages as they were in December 2026, not tried with a real Google account and thermostat yet.** NightOwl's side was tested against a pretend Google. Button names can differ.

**What the number is.** It is the temperature where the thermostat hangs. If that is a hallway, the nursery can be warmer or colder, and a thermometer in the nursery is the better guide. Google's description of this interface does not mention the separate Nest room sensors, so do not count on them.

**What it needs.** Google only gives this out through a "Device Access" project of your own. That costs US$5 once, paid to Google and not refundable. You need a personal Google account such as gmail.com (Google does not allow Workspace accounts from a school or company), and the thermostat must already be in that account. Old Nest accounts that were never moved to Google do not work. A computer makes the copying easier than a phone.

Google's own pages, in case something looks different: [Get started](https://developers.google.com/nest/device-access/get-started) and [Authorize an account](https://developers.google.com/nest/device-access/authorize).

## 1. A Google Cloud project

1. Open the [Google Cloud console](https://console.cloud.google.com/) with the Google account that has the thermostat, and create a project. The name does not matter.
2. Switch on the [Smart Device Management API](https://console.cloud.google.com/apis/library/smartdevicemanagement.googleapis.com) for that project.
3. Set up the consent screen (Google Auth platform): user type **External**, and add your own address as a test user.
4. Set its publishing status to **In production**. As long as it says "Testing", Google ends the permission after 7 days and you would have to give it again every week.
5. Create an OAuth client of the type **Web application** (Google's guide calls it "Web Server"). As the authorized redirect address enter exactly `https://www.google.com` (no slash at the end).
6. Copy the **client ID** and the **client secret**.

## 2. A Device Access project

1. Open the [Device Access console](https://console.nest.google.com/device-access), accept the terms and pay the US$5. Google ties this to the account, so check first that you are signed in with the right one.
2. Create a project there, enter the client ID from step 1, and choose **Disable** for events.
3. Copy its **Project ID**, the long code with dashes. It is not the ID of the Google Cloud project.

## 3. NightOwl

1. In NightOwl open Settings, Alerts, **Room temperature from a Nest thermostat**. Paste the three codes and press **Save**.
2. Press **Open Google's permission page**. Choose your Google account, switch on your home and the thermostat, and go on. Google then warns that it "hasn't verified this app". That is expected, because the app is the project you just made yourself: press **Advanced**, then the link that goes on to your project, then **Allow**.
3. You end on the normal Google search page. Copy the **whole address** of that page (it has `code=` in it), paste it into NightOwl and press **Connect**. The code works once and only for a short time.
4. With more than one thermostat, pick the one to use.

From then on NightOwl asks Google every 5 minutes.

## Good to know

- **What leaves your network:** the question for the thermostat's values, sent to Google. Nothing about the baby.
- **What the permission allows:** Google's permission for this also covers controlling the thermostat. NightOwl only reads. The permission is kept in `nest.json` in the config folder, readable by the account that runs NightOwl only. It is not in the database, its backups or a problem report.
- **When it stops working:** the card in Settings says why. "Google does not accept the permission any more" means that you need to do step 3 again. If that happens every week, look at the publishing status in step 1.
- **A number typed by hand** for one night (on the Night page) counts before the thermostat's.
- **To end it:** press **Forget this connection** in NightOwl, and remove the project from the connections in your Google Account.
