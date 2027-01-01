# ---------------------------------------------------------------- GitHub version: no download can hold up the run
# GitHub stops the build job after 120 minutes (.github/workflows/refresh.yml), and then nothing is published that day. The
# notebook's requests have a `timeout`, but that is the longest wait between two pieces of an answer: a service that sends a
# few bytes a minute is never cut off. And a service that takes connections and does not answer costs several timeouts per
# request: 53 minutes for the Palmer index alone, 2 hours for all of NOAA NCEI (measured in a drill on Jan 1, 2027).
# So every request of the run goes through two limits. A source that meets one fails as an outage: it keeps its last good
# values, the Sources window says so, and the next run asks again.
import threading

DOWNLOADS_END = time.time() + 75 * 60      # no request starts later; the rest of the run and its checks need about 15 minutes
ANSWER_TIMEOUTS = 4                        # a whole answer may take this many times its `timeout`


def within_limits(send):
    """SESSION.get or SESSION.post with both limits. Each request runs in a thread of its own, because a read that waits for
    the next bytes cannot be told to stop; one that takes too long is left behind and ends with the program."""
    def ask(url, timeout=90, **kwargs):
        left = DOWNLOADS_END - time.time()
        if left <= 0:
            raise ServiceUnavailable(url, "this run's time for downloads is used up")     # no retries: http_get passes it on
        result = {}

        def work():
            try:
                result["answer"] = send(url, timeout=min(timeout, left), **kwargs)
            except Exception as e:
                result["error"] = e
        request = threading.Thread(target=work, daemon=True)
        request.start()
        request.join(min(left, ANSWER_TIMEOUTS * timeout))
        if "error" in result:
            raise result["error"]
        if "answer" not in result:
            raise requests.Timeout("the answer took too long")
        return result["answer"]
    return ask


SESSION.get, SESSION.post = within_limits(SESSION.get), within_limits(SESSION.post)
