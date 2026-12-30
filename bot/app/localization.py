from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.methods import EditMessageText, SendDocument, SendMessage, SendPhoto
from aiogram.types import InlineKeyboardMarkup, Message, ReplyKeyboardMarkup

from app.database import get_user_language


TEXT_TRANSLATIONS = {
    "সাইট কোড লিখুন, যেমন CTG715:": "Enter a site code, e.g. CTG715:",
    "TT-র সাইট কোড লিখুন, যেমন CTG715:": "Enter the TT site code, e.g. CTG715:",
    "সাইট কোড লিখুন, যেমন CTG0715:": "Enter a site code, e.g. CTG0715:",
    "যে সাইটের চাবি দেখতে চান, সেই সাইট কোড লিখুন:": "Enter the site code to look up its keys:",
    "আপনার Employee ID লিখুন:": "Enter your Employee ID:",
    "ভাষা নির্বাচন করুন / Choose language:": "Choose language:",
    "ভাষা বাছাই": "Choose language",
    "আগের মেনু": "Previous menu",
    "সাইট খুঁজুন": "Search sites",
    "চাবি খুঁজুন": "Search keys",
    "TT তালিকা": "TT list",
    "Attendance মেনু": "Attendance menu",
    "সাইট কোড যোগ": "Add a site code",
    "সাইট কোড এডিট": "Edit a site code",
    "চাবি যোগ": "Add a key",
    "চাবি এডিট": "Edit a key",
    "চাবি পরিবর্তন": "Change a key",
    "পাসওয়ার্ড পরিবর্তন": "Change password",
    "Excel আপলোড": "Upload Excel",
    "TT Status বন্ধ": "Stop TT status",
    "সাইট কোড দিয়ে TT খোঁজ": "Search TT by site code",
    "Manual TT যোগ": "Add manual TT",
    "TT Tracker ডাউনলোড": "Download TT Tracker",
    "TT Excel রিপোর্ট": "TT Excel report",
    "ভাষা বাংলায় পরিবর্তন হয়েছে।": "Language changed to Bengali.",
    "Language set to English.": "Language set to English.",
    "প্রবেশের ধরন নির্বাচন করুন:": "Select a login type:",
    "অন ডিউটি:": "On duty:",
    "চালু TT:": "Open TTs:",
    "সমস্যা আছে:": "Issues:",
    "Admin পাসওয়ার্ড লিখুন:": "Enter the Admin password:",
    "Employee পাসওয়ার্ড লিখুন:": "Enter the Employee password:",
    "Master Admin পাসওয়ার্ড লিখুন:": "Enter the Master Admin password:",
    "পাসওয়ার্ড লিখুন:": "Enter the password:",
    "পাসওয়ার্ডটি মেলেনি। অনুগ্রহ করে আরেকবার চেষ্টা করুন:": "The password did not match. Please try again:",
    "Master Admin পাসওয়ার্ডটি মেলেনি। আবার চেষ্টা করুন:": "The Master Admin password did not match. Please try again:",
    "Master Admin পাসওয়ার্ডটি মেলেনি। আবার লিখুন:": "The Master Admin password did not match. Please enter it again:",
    " আবার লিখুন:": " Please enter it again:",
    "Master Admin প্রবেশ প্রয়োজন।": "Master Admin login is required.",
    "Master Admin প্রবেশ প্রয়োজন.": "Master Admin login is required.",
    "Admin প্রবেশ প্রয়োজন।": "Admin login is required.",
    "Admin প্রবেশ প্রয়োজন.": "Admin login is required.",
    "আগে Admin হিসেবে প্রবেশ করুন।": "Please log in as Admin first.",
    "Employee password দিয়ে প্রবেশ করুন।": "Please log in with the Employee password.",
    "Admin password দিয়ে প্রবেশ করুন।": "Please log in with the Admin password.",
    "এই TT tracking command শুধু private chat-এ ব্যবহার করুন.": "Use this TT tracking command only in a private chat.",
    "Master Admin প্রবেশ প্রয়োজন।": "Master Admin login is required.",
    "WhatsApp QR শুধু private chat-এ দেখানো যাবে।": "The WhatsApp QR can only be shown in a private chat.",
    "WhatsApp QR দেখতে Master Admin প্রবেশ প্রয়োজন।": "Master Admin login is required to view the WhatsApp QR.",
    "WhatsApp ইতিমধ্যে connected আছে।": "WhatsApp is already connected.",
    "WhatsApp session logged out। START.bat দিয়ে bridge চালু করে আবার চেষ্টা করুন।": "The WhatsApp session is logged out. Restart the WhatsApp bridge and try again.",
    "WhatsApp session logged out। Render worker restart করুন, তারপর WhatsApp Connect আবার চাপুন।": "The WhatsApp session is logged out. Restart the Render worker, then select WhatsApp Connect again.",
    "WhatsApp bridge এখনো চালু হচ্ছে। কয়েক সেকেন্ড অপেক্ষা করে WhatsApp Connect আবার চাপুন।": "WhatsApp bridge is still starting. Wait a few seconds and select WhatsApp Connect again.",
    "WhatsApp bridge disconnected। Render logs-এ whatsapp-bridge process ও connection error দেখুন।": "WhatsApp bridge disconnected. Check the Render logs for the whatsapp-bridge process and connection errors.",
    "WhatsApp bridge-এর status পাওয়া যায়নি। Latest Docker image deploy হয়েছে এবং Supervisor-এ whatsapp-bridge RUNNING আছে কিনা যাচাই করুন।": "No WhatsApp bridge status was found. Confirm the latest Docker image is deployed and whatsapp-bridge is RUNNING in Supervisor.",
    "এই QR code-এর মেয়াদ শেষ। কিছুক্ষণ অপেক্ষা করে WhatsApp Connect আবার চাপুন।": "This QR code has expired. Wait briefly, then select WhatsApp Connect again.",
    "WhatsApp QR status পড়া যায়নি। Bridge log দেখে আবার চেষ্টা করুন।": "Could not read WhatsApp QR status. Check the bridge logs and try again.",
    "WhatsApp QR এখনো ready নয়। Bridge চালু আছে কিনা দেখুন, তারপর কিছুক্ষণ পরে আবার চাপুন।": "The WhatsApp QR is not ready yet. Check that the bridge is running, then try again shortly.",
    "WhatsApp → Linked devices → Link a device থেকে scan করুন। QR code দ্রুত expire হয়; না হলে WhatsApp Connect আবার চাপুন.": "Scan from WhatsApp → Linked devices → Link a device. QR codes expire quickly; select WhatsApp Connect again if needed.",
    "WhatsApp → Linked devices → Link a device থেকে scan করুন। QR code দ্রুত expire হয়; না হলে WhatsApp Connect আবার চাপুন।": "Scan from WhatsApp → Linked devices → Link a device. QR codes expire quickly; select WhatsApp Connect again if needed.",
    "OPERATION — Home": "OPERATION — Home",
    "site_management": "Site code management",
    "key_management": "Key management",
    "employee_management": "Employee management",
    "সাইট কোড পরিচালনা": "Site code management",
    "চাবি পরিচালনা": "Key management",
    "Employee পরিচালনা": "Employee management",
    "কোন পাসওয়ার্ড পরিবর্তন করবেন?": "Which password do you want to change?",
    "নতুন পাসওয়ার্ড লিখুন (কমপক্ষে ৮ অক্ষর):": "Enter a new password (at least 8 characters):",
    "পাসওয়ার্ড পরিবর্তন হয়েছে। .env ফাইলও আপডেট করা হয়েছে।": "Password changed. The .env file was also updated.",
    "তালিকা থেকে একটি পাসওয়ার্ড নির্বাচন করুন।": "Select a password from the list.",
    "নতুন পাসওয়ার্ড লিখুন (কমপক্ষে ৮ অক্ষর):": "Enter a new password (at least 8 characters):",
    "কোন ধরনের Excel আপলোড করবেন?": "Which type of Excel file do you want to upload?",
    "Site Excel অথবা Key Excel নির্বাচন করুন।": "Select Site Excel or Key Excel.",
    "এখন .xlsx ফাইলটি পাঠান:": "Now send the .xlsx file:",
    "শুধু .xlsx বা .xlsm Excel ফাইল দিন।": "Please send an .xlsx or .xlsm Excel file.",
    "Excel ধরন নির্বাচন হয়নি। আবার Excel Upload চাপুন।": "No Excel type was selected. Select Excel Upload again.",
    "⏳ Excel ফাইল যাচাই ও import হচ্ছে...": "⏳ Validating and importing the Excel file...",
    "Excel ডাটা আমদানি সম্পন্ন। প্রক্রিয়াকৃত রেকর্ড: ": "Excel import complete. Records processed: ",
    "অনুগ্রহ করে .xlsx বা .xlsm ফাইল পাঠান।": "Please send an .xlsx or .xlsm file.",
    "Master Admin থেকে Employee যোগ করুন।": "Add employees from the Master Admin menu.",
    "সাইট কোডটি ঠিক মনে হচ্ছে না। যেমন: CTG715 অথবা 715": "That site code does not look valid. For example: CTG715 or 715",
    "সঠিক সাইট কোড লিখুন, যেমন CTG715:": "Enter a valid site code, e.g. CTG715:",
    "একটি সঠিক সাইট কোড লিখুন, যেমন CTG715:": "Enter one valid site code, e.g. CTG715:",
    "সাইট কোড সঠিক নয়। যেমন CTG715 বা CGHTZ03 লিখুন:": "Invalid site code. Enter a code such as CTG715 or CGHTZ03:",
    "সাইট কোড সঠিক নয়। যেমন CTG715 বা CGHTZ03 লিখুন।": "Invalid site code. Enter a code such as CTG715 or CGHTZ03.",
    "একটি সঠিক সাইট কোড লিখুন:": "Enter one valid site code:",
    "এই সাইট কোড ডাটাবেসে নেই। আবার লিখুন:": "This site code is not in the database. Enter it again:",
    "সাইটটি ডাটাবেসে পাওয়া যায়নি।": "The site was not found in the database.",
    "জায়গার নাম লিখুন:": "Enter the place name:",
    "সাইটের ঠিকানা লিখুন:": "Enter the site address:",
    "Lat-Long লিখুন, যেমন 22.3569, 91.7832:": "Enter latitude and longitude, e.g. 22.3569, 91.7832:",
    "সঠিক Lat-Long লিখুন, যেমন 22.3569, 91.7832:": "Enter valid latitude and longitude, e.g. 22.3569, 91.7832:",
    "জায়গার নাম ১ থেকে ২০০ অক্ষরের মধ্যে লিখুন:": "Enter a place name between 1 and 200 characters:",
    "ঠিকানা ১ থেকে ৫০০ অক্ষরের মধ্যে লিখুন:": "Enter an address between 1 and 500 characters:",
    "✅ সেভ হইছে": "✅ Saved",
    "📍 সাইট কোড: ": "📍 Site code: ",
    "🏠 জায়গার নাম: ": "🏠 Place name: ",
    "🗺 ঠিকানা: ": "🗺 Address: ",
    "বর্তমান তথ্য:": "Current details:",
    "কোন তথ্য বদলাবেন?": "Which detail do you want to change?",
    "তথ্য নেই": "Not available",
    "নতুন জায়গার নাম লিখুন:": "Enter the new place name:",
    "নতুন ঠিকানা লিখুন:": "Enter the new address:",
    "নতুন Lat-Long লিখুন, যেমন 22.3569, 91.7832:": "Enter the new latitude and longitude, e.g. 22.3569, 91.7832:",
    "চাবির সাইট কোড লিখুন:": "Enter the key's site code:",
    "চাবির অবস্থান লিখুন:": "Enter the key location:",
    "চাবির পাওয়ার তথ্য লিখুন:": "Enter the key power details:",
    "🗝 সাইট: ": "🗝 Site: ",
    "📍 অবস্থান: ": "📍 Location: ",
    "⚡ পাওয়ার তথ্য: ": "⚡ Power details: ",
    "যে সাইট কোড এডিট করবেন সেটি লিখুন:": "Enter the site code you want to edit:",
    "যে সাইটের চাবি এডিট করবেন তার সাইট কোড লিখুন:": "Enter the site code whose key you want to edit:",
    "বর্তমান চাবির তথ্য:": "Current key details:",
    "কোনটি বদলাবেন?": "Which item do you want to change?",
    "নতুন অবস্থান লিখুন:": "Enter the new location:",
    "নতুন পাওয়ার তথ্য লিখুন:": "Enter the new power details:",
    "চাবির তথ্য আর পাওয়া যায়নি।": "Key details were not found.",
    "এই সাইটের চাবির তথ্য পাওয়া যায়নি। আবার সাইট কোড লিখুন:": "No key details were found for this site. Enter the site code again:",
    "চাবির অবস্থান ১ থেকে ৫০০ অক্ষরের মধ্যে লিখুন:": "Enter a key location between 1 and 500 characters:",
    "পাওয়ার তথ্য ১ থেকে ৫০০ অক্ষরের মধ্যে লিখুন:": "Enter power details between 1 and 500 characters:",
    "তথ্য ১ থেকে ৫০০ অক্ষরের মধ্যে লিখুন:": "Enter information between 1 and 500 characters:",
    "তালিকা থেকে কোন তথ্য বদলাবেন বাছাই করুন:": "Choose which detail to change from the list:",
    "তালিকা থেকে অবস্থান অথবা পাওয়ার তথ্য বাছাই করুন:": "Choose Location or Power details from the list:",
    "এই সাইটে একই চাবির তথ্য আগে থেকেই আছে। নতুন তথ্য দিন:": "This site already has the same key details. Enter different details:",
    "এই একই চাবির তথ্য আগে থেকেই আছে। অন্য তথ্য লিখুন:": "These key details already exist. Enter different details:",
    "📊 আজকের Attendance": "📊 Today's attendance",
    "উপস্থিত (": "Present (",
    "অনুপস্থিত (": "Absent (",
    "কেউ Attendance দেয়নি": "No one has checked in",
    "সবাই উপস্থিত": "Everyone is present",
    "✅ Attendance হইছে: ": "✅ Attendance marked: ",
    "আজকের Attendance আগেই আছে: ": "Attendance was already recorded today: ",
    "কর্মীর নাম বা Employee ID বাছাই/লিখুন:": "Select or enter the employee name or ID:",
    "নাম/ID তালিকায় নেই। আবার বাছাই বা লিখুন:": "That name/ID is not in the list. Select or enter it again:",
    "সক্রিয় Employee তালিকা খালি।": "The active employee list is empty.",
    "সক্রিয় Employee ID পাওয়া যায়নি। আবার ID লিখুন:": "No active employee has that ID. Enter the ID again:",
    "এই Employee ID পাওয়া যায়নি। আবার ID লিখুন:": "That Employee ID was not found. Enter it again:",
    "Employee পাওয়া যায়নি। তালিকা refresh করে আবার চেষ্টা করুন।": "Employee not found. Refresh the list and try again.",
    "Employee তালিকা খালি.": "The employee list is empty.",
    "Employee তালিকা খালি।": "The employee list is empty.",
    "Employee তালিকা খালি। Master Admin থেকে Employee যোগ করুন।": "The employee list is empty. Add employees from the Master Admin menu.",
    "⏳ Employee status লোড হচ্ছে...": "⏳ Loading employee status...",
    " জন)": " employees)",
    "⏳ Movement data লোড হচ্ছে...": "⏳ Loading movement data...",
    "⏳ Employee details লোড হচ্ছে...": "⏳ Loading employee details...",
    "⏳ আজকের কাজের তথ্য লোড হচ্ছে...": "⏳ Loading today's work details...",
    "নামের বাটনে চাপলে বিস্তারিত দেখা যাবে:": "Select an employee's name to view details:",
    "নামের বাটনে চাপলে Employee profile দেখা যাবে।": "Select an employee's name to view their profile.",
    "গন্তব্য নেই": "No destination",
    "লোকেশন পাওয়া যায়নি": "Location unavailable",
    "👷 নাম: ": "👷 Name: ",
    "📱 ফোন: ": "📱 Phone: ",
    "❌ নেই": "❌ not marked",
    "✅ আছে · ": "✅ marked · ",
    "\nসাম্প্রতিক Attendance:": "\nRecent attendance:",
    "\nএখনও কোনো Attendance রেকর্ড নেই।": "\nNo attendance has been recorded yet.",
    "কর্মী assign হয়নি": "No employee assigned",
    "\nবর্তমান Lat/Long: ": "\nCurrent Lat/Long: ",
    "🏠 জায়গা: ": "🏠 Place: ",
    "⚡ পাওয়ার: ": "⚡ Power: ",
    "ETA নেই": "ETA unavailable",
    "অফ ডিউটি": "Off duty",
    "অন ডিউটি": "On duty",
    "GPS/ডাটা অফ অথবা ৩০ মিনিটের বেশি পুরোনো update": "GPS/data is off or the last update is over 30 minutes old",
    "স্ট্যাটাস:": "Status:",
    "লোকেশন:": "Location:",
    "ম্যাপ:": "Map:",
    "গন্তব্য সাইট:": "Destination site:",
    "কাজ:": "Work:",
    "বাসার ঠিকানা:": "Home address:",
    "পদবি:": "Designation:",
    "মোবাইল:": "Mobile:",
    "ব্যাটারি:": "Battery:",
    "নেটওয়ার্ক:": "Network:",
    "শেষ update:": "Last update:",
    " সেকেন্ড আগে": " seconds ago",
    "শেষ update-এর সময় সঠিক নয়": "Last update time is invalid",
    "এখনও কোনো live location update পাওয়া যায়নি": "No live location update has been received yet",
    "OFF/অজানা": "OFF/Unknown",
    "নতুন Employee যোগ করুন।": "Add a new employee.",
    "Employee ID | নাম লিখুন। উদাহরণ: EMP001 | Rahim": "Enter Employee ID | Name. Example: EMP001 | Rahim",
    "এই Employee ID আগে থেকেই আছে।": "This Employee ID already exists.",
    "Employee যোগ হয়েছে: ": "Employee added: ",
    "যে Employee বাদ দেবেন, তার ID লিখুন:": "Enter the ID of the employee to remove:",
    "Employee বাদ দেওয়া হয়েছে।": "Employee removed.",
    "সঠিক Employee ID লিখুন:": "Enter a valid Employee ID:",
    "সক্রিয় Employee ID পাওয়া যায়নি।": "No active Employee ID was found.",
    "যে সক্রিয় Employee-র তথ্য দেবেন, তার ID লিখুন:": "Enter the ID of the active employee whose details you want to update:",
    "বাসার ঠিকানা": "Home address",
    "পদবি": "Designation",
    "মোবাইল লিখুন।": "Mobile number.",
    "উদাহরণ: Agrabad, Chattogram | Technician | +8801XXXXXXXXX": "Example: Agrabad, Chattogram | Technician | +8801XXXXXXXXX",
    "ফরম্যাট ঠিক নয়। লিখুন: EmployeeID | নাম": "Invalid format. Use: EmployeeID | Name",
    "তথ্য সঠিক নয়। ঠিকানা | পদবি | মোবাইল ফরম্যাটে আবার লিখুন:": "Invalid information. Enter it as Address | Designation | Mobile:",
    "এখন Employee-র ছবি পাঠান, অথবা বাদ দিতে /skip লিখুন:": "Send the employee's photo now, or type /skip to skip it:",
    "Employee-র তথ্য ও ছবি সংরক্ষিত হয়েছে।": "Employee details and photo have been saved.",
    "ব্যক্তিগত তথ্য সংরক্ষিত হয়েছে; ছবি বাদ দেওয়া হয়েছে।": "Personal details have been saved; no photo was added.",
    "ছবি পাঠান অথবা /skip লিখুন।": "Send a photo or type /skip.",
    "ছবিটি ৫ MB-এর মধ্যে হতে হবে। আবার ছবি দিন বা /skip লিখুন:": "The photo must be 5 MB or smaller. Send another photo or type /skip:",
    "ছবিটি ৫ MB-এর মধ্যে হতে হবে। অন্য ছবি দিন বা /skip লিখুন:": "The photo must be 5 MB or smaller. Send another photo or type /skip:",
    "ছবি ডাউনলোড করা যায়নি: ": "Could not download photo: ",
    "Employee আর সক্রিয় নেই।": "The employee is no longer active.",
    "অফিসের latitude, longitude লিখুন। উদাহরণ: 22.3569, 91.7832": "Enter the office latitude and longitude. Example: 22.3569, 91.7832",
    "Lat, Long সঠিকভাবে লিখুন, যেমন: 22.3569, 91.7832": "Enter valid latitude and longitude, e.g. 22.3569, 91.7832",
    "অফিসের অবস্থান সংরক্ষিত: ": "Office location saved: ",
    "Attendance WhatsApp গ্রুপ সেট করতে Master Admin প্রবেশ প্রয়োজন।": "Master Admin login is required to configure the attendance WhatsApp group.",
    "WhatsApp গ্রুপের ID লিখুন (যেমন 120363...@g.us)। ID bridge চালুর পর terminal-এ দেখা যায়:": "Enter the WhatsApp group ID (e.g. 120363...@g.us). The ID appears in the terminal after the bridge starts:",
    "সঠিক WhatsApp group ID লিখুন, যেমন 120363...@g.us:": "Enter a valid WhatsApp group ID, e.g. 120363...@g.us:",
    "✅ Attendance WhatsApp গ্রুপ সংরক্ষিত: ": "✅ Attendance WhatsApp group saved: ",
    "গ্রুপ সংরক্ষণ করা যায়নি: ": "Could not save group: ",
    "📋 আজকের Attendance": "📋 Today's attendance",
    "উপস্থিত (": "Present (",
    "অনুপস্থিত (": "Absent (",
    "কেউ Attendance দেয়নি": "No one has checked in",
    "সবাই উপস্থিত": "Everyone is present",
    "📊 TT Live Status · ": "📊 TT Live Status · ",
    "🆕 নতুন TT এসেছে": "🆕 New TT received",
    "মোট TT:": "Total TTs:",
    "Sending receive:": "Sendings received:",
    "TT-র সাথে Sending মিলে:": "TTs matched with a Sending:",
    "Pending / অসম্পন্ন:": "Pending / incomplete:",
    "সম্পন্ন:": "Completed:",
    "Area অনুযায়ী:": "By area:",
    "কোনো TT নেই": "No TTs",
    "প্রতি ১৫ সেকেন্ডে স্বয়ংক্রিয়ভাবে আপডেট হবে। /ttstop দিয়ে বন্ধ করুন।": "Auto-refreshes every 15 seconds. Use /ttstop to stop.",
    "সাইট কোড সঠিক নয়। যেমন CTG715 বা CGHTZ03 লিখুন:": "Invalid site code. Enter a code such as CTG715 or CGHTZ03:",
    "সাইট কোড সঠিক নয়। যেমন CTG715 বা CGHTZ03 লিখুন।": "Invalid site code. Enter a code such as CTG715 or CGHTZ03.",
    "সাইটের TT history লোড হয়নি। ডাটাবেস সংযোগ যাচাই করুন।": "Could not load site TT history. Check the database connection.",
    "TT / কাজ:": "TT / Work:",
    "আসছে ": "Received ",
    "প্রেরক:": "Sender:",
    "গ্রুপ/উৎস:": "Group/source:",
    "গ্রুপ:": "Group:",
    "অপেক্ষায়": "Pending",
    "প্রেরক অজানা": "Unknown sender",
    " মিনিটে": " min",
    " মিনিট": " min",
    "কর্মী:": "Employee:",
    "পৌঁছেছে:": "Arrived:",
    "অবস্থা:": "Status:",
    "✅ শেষ": "✅ Completed",
    "⏳ অসম্পন্ন": "⏳ Incomplete",
    "WhatsApp মেসেজ:": "WhatsApp messages:",
    "আজ এই সাইটের কোনো TT বা রিপোর্ট পাওয়া যায়নি।": "No TT or report was found for this site today.",
    "Admin menu": "Admin menu",
    "কাজের তথ্য": "Work details",
    "আজকের TT/কাজের তথ্য:": "Today's TT/work details:",
    "আজকের TT/কাজের তথ্য নেই।": "No TT/work details for today.",
    "আজকের TT নেই।": "No TTs for today.",
    "বিবরণ নেই": "No description",
    "Employee নেই": "No employee assigned",
    "অবস্থা": "Status",
    "Assign/ETA দিতে চালু TT-তে চাপুন।": "Select an active TT to assign an employee and ETA.",
    "দায়িত্ব:": "Assigned to:",
    "সময়:": "Time:",
    "পাওয়া:": "Received:",
    "গ্রুপ:": "Group:",
    "প্রেরক:": "Sender:",
    "❌ পাওয়া যায় নাই:": "❌ Not found:",
    "📍 জায়গা:": "📍 Place:",
    "📏 অফিস থেকে দূরত্ব:": "📏 Distance from office:",
    "🔑 চাবি:": "🔑 Keys:",
    "🔑 ": "🔑 ",
    "-এর চাবি": " key",
    "চাবির সাইট কোড লিখুন:": "Enter the key's site code:",
    "সাইট কোড লিখুন, যেমন CTG715:": "Enter a site code, e.g. CTG715:",
    "TT আসার সময় লিখুন (HH:MM, যেমন 14:35):": "Enter the TT received time (HH:MM, e.g. 14:35):",
    "সময় HH:MM লিখুন, যেমন 14:35; অথবা YYYY-MM-DD HH:MM দিন:": "Enter time as HH:MM (e.g. 14:35) or YYYY-MM-DD HH:MM:",
    "কে ফোন বা মেসেজ করে TT জানিয়েছে তার নাম লিখুন:": "Enter the name of the person who reported the TT by phone or message:",
    "নাম লিখুন:": "Enter a name:",
    "কি সমস্যা হয়েছে লিখুন:": "Describe the issue:",
    "সমস্যার বিবরণ লিখুন:": "Enter a description of the issue:",
    "✅ Manual TT যোগ হয়েছে": "✅ Manual TT added",
    "সাইট:": "Site:",
    "সময়:": "Time:",
    "জানিয়েছে:": "Reported by:",
    "সমস্যা:": "Issue:",
    "একই সাইট কোড ও মিনিটে TT আগে থেকেই আছে; duplicate যোগ হয়নি।": "A TT for this site and minute already exists; no duplicate was added.",
    "TT সংরক্ষণ হয়নি। ডাটাবেস ও সাইট কোড যাচাই করে আবার চেষ্টা করুন।": "TT was not saved. Check the database and site code, then try again.",
    "Admin password দিয়ে প্রবেশ করুন।": "Please log in with the Admin password.",
    "TT Tracker শুধু private chat-এ ডাউনলোড করুন.": "Download the TT Tracker only in a private chat.",
    "তারিখ YYYY-MM-DD ফরম্যাটে দিন, যেমন /ttdownload 2025-06-30": "Enter the date as YYYY-MM-DD, e.g. /ttdownload 2025-06-30",
    "তারিখ YYYY-MM-DD ফরম্যাটে দিন। উদাহরণ: /ttexport 2025-06-30": "Enter the date as YYYY-MM-DD, e.g. /ttexport 2025-06-30",
    "TT Tracker তৈরি হয়নি। মূল TT Tracker Excel ফাইলটি আছে কি না যাচাই করুন।": "Could not create the TT Tracker. Check that the original TT Tracker Excel template is available.",
    "TT Excel রিপোর্ট তৈরি হয়নি। Template ও ডাটাবেসের ফাইল access যাচাই করুন।": "Could not create the TT Excel report. Check access to the template and database files.",
    "TT Excel রিপোর্ট": "TT Excel report",
    " · 07:00–17:00 TT রিপোর্ট": " · 07:00–17:00 TT report",
    "TT live status শুধু private chat-এ দেখানো যাবে।": "TT live status can only be shown in a private chat.",
    "TT live status বন্ধ করা হয়েছে।": "TT live status has been stopped.",
    "Admin পাসওয়ার্ড লিখুন:": "Enter the Admin password:",
    "Master Admin পাসওয়ার্ড লিখুন:": "Enter the Master Admin password:",
    "কোন পাসওয়ার্ড পরিবর্তন করবেন?": "Which password do you want to change?",
    "নতুন পাসওয়ার্ড লিখুন (কমপক্ষে ৮ অক্ষর):": "Enter a new password (at least 8 characters):",
    "পাসওয়ার্ড পরিবর্তন হয়েছে। .env ফাইলও আপডেট করা হয়েছে।": "Password changed. The .env file was also updated.",
    "তালিকা থেকে কোন তথ্য বদলাবেন বাছাই করুন:": "Choose which detail to change from the list:",
    "কোন ধরনের Excel আপলোড করবেন?": "Which type of Excel file do you want to upload?",
    "Excel ফাইল পড়া যায়নি: ": "Could not read the Excel file: ",
    "অনুগ্রহ করে .xlsx বা .xlsm ফাইল পাঠান।": "Please send an .xlsx or .xlsm file.",
    "Employee ID | নাম লিখুন। উদাহরণ: EMP001 | Rahim": "Enter Employee ID | Name. Example: EMP001 | Rahim",
    "এই Employee ID আগে থেকেই আছে।": "This Employee ID already exists.",
    "যে Employee বাদ দেবেন, তার ID লিখুন:": "Enter the ID of the employee to remove:",
    "Employee বাদ দেওয়া হয়েছে।": "Employee removed.",
    "সক্রিয় Employee ID পাওয়া যায়নি। আবার ID লিখুন:": "No active employee has that ID. Enter the ID again:",
    "সক্রিয় Employee ID পাওয়া যায়নি।": "No active employee was found.",
    "সঠিক Employee ID লিখুন:": "Enter a valid Employee ID:",
    "বাসার ঠিকানা | পদবি | মোবাইল লিখুন।": "Enter Home address | Designation | Mobile.",
    "উদাহরণ: Agrabad, Chattogram | Technician | +8801XXXXXXXXX": "Example: Agrabad, Chattogram | Technician | +8801XXXXXXXXX",
    "ফরম্যাট ঠিক নয়। লিখুন: EmployeeID | নাম": "Invalid format. Use: EmployeeID | Name",
    "তথ্য সঠিক নয়। ঠিকানা | পদবি | মোবাইল ফরম্যাটে আবার লিখুন:": "Invalid information. Enter it as Address | Designation | Mobile:",
    "এখন Employee-র ছবি পাঠান, অথবা বাদ দিতে /skip লিখুন:": "Send the employee's photo now, or type /skip to skip it:",
    "Employee-র তথ্য ও ছবি সংরক্ষিত হয়েছে।": "Employee details and photo have been saved.",
    "ব্যক্তিগত তথ্য সংরক্ষিত হয়েছে; ছবি বাদ দেওয়া হয়েছে।": "Personal details have been saved; no photo was added.",
    "ছবি পাঠান অথবা /skip লিখুন।": "Send a photo or type /skip.",
    "ছবিটি ৫ MB-এর মধ্যে হতে হবে। আবার ছবি দিন বা /skip লিখুন:": "The photo must be 5 MB or smaller. Send another photo or type /skip:",
    "ছবিটি ৫ MB-এর মধ্যে হতে হবে। অন্য ছবি দিন বা /skip লিখুন:": "The photo must be 5 MB or smaller. Send another photo or type /skip:",
    "ছবি ডাউনলোড করা যায়নি: ": "Could not download the photo: ",
    "Employee আর সক্রিয় নেই।": "The employee is no longer active.",
    "অফিসের latitude, longitude লিখুন। উদাহরণ: 22.3569, 91.7832": "Enter the office latitude and longitude. Example: 22.3569, 91.7832",
    "Lat, Long সঠিকভাবে লিখুন, যেমন: 22.3569, 91.7832": "Enter valid latitude and longitude, e.g. 22.3569, 91.7832",
    "অফিসের অবস্থান সংরক্ষিত: ": "Office location saved: ",
    "TT-তে Employee ও ETA assign হয়েছে।": "Employee and ETA assigned to the TT.",
    "TT আর চালু নেই; তালিকা refresh করুন।": "The TT is no longer active; refresh the list.",
    "Admin প্রবেশ প্রয়োজন।": "Admin login is required.",
    "TT ID সঠিক নয়।": "Invalid TT ID.",
    "চালু TT পাওয়া যায়নি।": "No active TT was found.",
    "TT-র জন্য Employee ID দিন:": "Enter the Employee ID for this TT:",
    "ETA মিনিটে লিখুন (০ থেকে ৬০০):": "Enter the ETA in minutes (0 to 600):",
    "ETA পূর্ণ মিনিটে লিখুন, যেমন 25:": "Enter the ETA as a whole number of minutes, e.g. 25:",
    "ETA ০ থেকে ৬০০ মিনিটের মধ্যে দিন:": "Enter an ETA between 0 and 600 minutes:",
    "কোন পাসওয়ার্ড পরিবর্তন করবেন?": "Which password do you want to change?",
    "Master Admin প্রবেশ প্রয়োজন।": "Master Admin login is required.",
    "Admin menu": "Admin menu",
    "Site Excel অথবা Key Excel নির্বাচন করুন।": "Select Site Excel or Key Excel.",
    "সাইট কোড সঠিক নয়।": "Invalid site code.",
    "এলাকা অনুযায়ী:": "By area:",
    "Area অনুযায়ী:": "By area:",
}

BUTTON_TRANSLATIONS = {
    "বাংলা": "Bengali",
    "📍 সাইট": "📍 Sites",
    "🗝 চাবি": "🗝 Keys",
    "📋 কাজের তথ্য": "📋 Work details",
    "📋 আজকের TT": "📋 Today's TT",
    "🔍 সাইট কোড দিয়া খোঁজো": "🔍 Search by site code",
    "➕ TT ম্যানুয়াল যোগ": "➕ Add TT manually",
    "📥 TT Tracker ডাউনলোড": "📥 Download TT Tracker",
    "🔑 পাসওয়ার্ড পরিবর্তন": "🔑 Change password",
    "📊 Excel আপলোড": "📊 Upload Excel",
    "👷 Employee পরিচালনা": "👷 Manage employees",
    "🏢 অফিসের অবস্থান": "🏢 Office location",
    "📍 সাইট কোড পরিচালনা": "📍 Manage site codes",
    "🗝 চাবি পরিচালনা": "🗝 Manage keys",
    "➕ সাইট কোড যোগ": "➕ Add site code",
    "✏️ সাইট কোড এডিট": "✏️ Edit site code",
    "➕ চাবি যোগ": "➕ Add key",
    "✏️ চাবি এডিট": "✏️ Edit key",
    "জায়গার নাম": "Place name",
    "ঠিকানা": "Address",
    "অবস্থান": "Location",
    "পাওয়ার তথ্য": "Power details",
    "✋ ম্যানুয়াল Attendance": "✋ Manual attendance",
    "👥 Attendance গ্রুপ কানেক্ট": "👥 Connect attendance group",
    "📊 আজকের Attendance": "📊 Today's attendance",
    "➕ Employee যোগ": "➕ Add employee",
    "➖ Employee বাদ": "➖ Remove employee",
    "🪪 Employee তথ্য/ছবি": "🪪 Employee details/photo",
    "🗺 Maps-এ খোলো": "🗺 Open in Maps",
    "🔑 চাবির তথ্য": "🔑 Key details",
}

_TEXT_TRANSLATIONS = {**TEXT_TRANSLATIONS, **BUTTON_TRANSLATIONS}
_ORDERED_TRANSLATIONS = sorted(
    _TEXT_TRANSLATIONS.items(),
    key=lambda item: len(item[0]),
    reverse=True,
)
_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_ENGLISH_BUTTON_INPUTS = {
    english: bengali for bengali, english in BUTTON_TRANSLATIONS.items()
}


def translate_text(text: str, language: str) -> str:
    if language != "en":
        return text
    translated = text
    for source, target in _ORDERED_TRANSLATIONS:
        translated = translated.replace(source, target)
    return translated.translate(_BENGALI_DIGITS)


def translate_button_input(text: str) -> str:
    return _ENGLISH_BUTTON_INPUTS.get(text, text)


def translate_markup(markup, language: str):
    if language != "en":
        return markup
    if isinstance(markup, ReplyKeyboardMarkup):
        rows = [
            [
                button.model_copy(update={"text": translate_text(button.text, language)})
                for button in row
            ]
            for row in markup.keyboard
        ]
        return markup.model_copy(update={"keyboard": rows})
    if isinstance(markup, InlineKeyboardMarkup):
        rows = [
            [
                button.model_copy(update={"text": translate_text(button.text, language)})
                for button in row
            ]
            for row in markup.inline_keyboard
        ]
        return markup.model_copy(update={"inline_keyboard": rows})
    return markup


class LocalizationRequestMiddleware(BaseRequestMiddleware):
    async def __call__(self, make_request, bot, method):
        chat_id = getattr(method, "chat_id", None)
        if not isinstance(chat_id, int) or chat_id <= 0:
            return await make_request(bot, method)

        language = get_user_language(chat_id)
        if language != "en":
            return await make_request(bot, method)

        updates = {}
        if isinstance(method, (SendMessage, EditMessageText)):
            updates["text"] = translate_text(method.text, language)
        elif isinstance(method, (SendPhoto, SendDocument)) and method.caption:
            updates["caption"] = translate_text(method.caption, language)

        if hasattr(method, "reply_markup") and method.reply_markup is not None:
            updates["reply_markup"] = translate_markup(method.reply_markup, language)
        if updates:
            method = method.model_copy(update=updates)
        return await make_request(bot, method)


class LocalizedButtonInputMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        if (
            isinstance(event, Message)
            and event.from_user
            and event.text
            and get_user_language(event.from_user.id) == "en"
        ):
            translated = translate_button_input(event.text)
            if translated != event.text:
                event = event.model_copy(update={"text": translated})
        return await handler(event, data)
