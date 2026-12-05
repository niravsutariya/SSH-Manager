"""Discover macOS share extensions for exported host configuration text."""
import sys


def sharing_services(text):
    if sys.platform != 'darwin':
        return []
    from AppKit import NSSharingService
    return [(str(service.menuItemTitle() or service.title()).rstrip('…').removesuffix('...'), service)
            for service in NSSharingService.sharingServicesForItems_([text])]
