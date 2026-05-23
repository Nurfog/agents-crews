import queue
import threading
import logging

logger = logging.getLogger(__name__)

_task_queue: queue.Queue = queue.Queue()
_worker_thread: threading.Thread | None = None


def _worker_loop():
    """Bucle del worker: toma 1 tarea a la vez de la cola (FIFO)."""
    while True:
        func, args, kwargs = _task_queue.get()
        try:
            func(*args, **kwargs)
        except Exception as e:
            logger.exception("Error en tarea encolada: %s", e)
        finally:
            _task_queue.task_done()


def start_worker():
    """Inicia el worker en un hilo daemon (1 solo worker = no satura VRAM)."""
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        return
    _worker_thread = threading.Thread(target=_worker_loop, daemon=True)
    _worker_thread.start()
    logger.info("Worker de cola FIFO iniciado")


def enqueue(func, *args, **kwargs):
    """Encola una función para ejecución FIFO (1 tarea a la vez)."""
    _task_queue.put((func, args, kwargs))
