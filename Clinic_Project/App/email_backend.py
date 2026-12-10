import ssl
import certifi

from django.core.mail.backends.smtp import EmailBackend as DjangoSMTPBackend


class EmailBackend(DjangoSMTPBackend):
    """Same as Django's SMTP backend, but verifies the mail server's
    certificate using certifi's up-to-date root list instead of the
    Windows certificate store, which can be out of date on some machines
    and cause 'certificate verify failed' errors."""

    @property
    def ssl_context(self):
        if self.ssl_certfile or self.ssl_keyfile:
            return super().ssl_context
        return ssl.create_default_context(cafile=certifi.where())