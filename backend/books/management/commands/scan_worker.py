import logging

from django.core.management.base import BaseCommand

from books import worker


class Command(BaseCommand):
    help = "Process uploaded bookshelf scans in the background (use with SCAN_WORKER=external)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="process what is queued, then exit")

    def handle(self, *args, once=False, **options):
        logging.getLogger("books").setLevel(logging.INFO)
        if once:
            worker.requeue_stale()
            n = worker.process_pending()
            self.stdout.write(self.style.SUCCESS(f"Processed {n} scan(s)."))
            return
        self.stdout.write("Scan worker started – waiting for scans (Ctrl+C to stop).")
        try:
            worker.run_forever()
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")
