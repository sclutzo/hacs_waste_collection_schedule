# Anne Arundel County, Maryland

This source looks up the regular collection day and service area in the county’s GIS. It generates a rolling 12-week calendar for trash, recycling, and yard waste and applies schedule changes from the [official holiday table](https://www.aacounty.org/public-works/waste-management/curbside-collection/holiday-collection-schedule). Use the county’s [curbside collection page](https://www.aacounty.org/public-works/waste-management/curbside-collection) to check your service.

## Address entry

Enter a numeric house number and street name with its street type, followed by a comma and a five-digit ZIP code. City and state after the comma and a correctly formatted ZIP+4 are optional. The lookup uses the county’s exact street fields. Street directions, addresses without a street type, house numbers with letters, and unit numbers may fail to match. Enter a valid ZIP. The beta’s parser can accept the last five digits of some malformed longer ZIP strings.

The public Andy Smith Equestrian Center is the live verification case. Its county GIS address is `580 Broadneck Road, 21409`. The county reports Thursday service in Area 10.

## Provisional schedule dates

When the county has not published a holiday table for a year covered by the calendar, the integration projects the regular weekday schedule for that part of the calendar and logs a warning. Those dates are provisional. Check the county’s holiday page before relying on a projected pickup, especially near New Year. Emergency route changes and weather delays may also be announced separately by the county.

## Address privacy

The address you enter is sent to Anne Arundel County’s GIS to perform the lookup and is stored in your local Home Assistant configuration. Calendar events show the service area. The **Collection address** diagnostic starts disabled for new entities. If you enable it, the address can be visible in entity history, dashboards, and shared diagnostics. Existing entities retain their current enabled setting. Keep private addresses out of screenshots, logs, and support posts.
