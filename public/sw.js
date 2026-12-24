self.addEventListener('push', function (event) {
  let data = { title: 'TravelCreative Reminder', body: 'You have a travel milestone reminder.', url: '/reminders' };
  try {
    if (event.data) {
      data = Object.assign(data, event.data.json());
    }
  } catch {
    // Fallback to default notification payload
  }

  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      tag: data.booking_id ? `tc-booking-${data.booking_id}` : 'tc-reminder',
      data: { url: data.url || '/reminders' },
    })
  );
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || '/reminders';
  event.waitUntil(clients.openWindow(targetUrl));
});

