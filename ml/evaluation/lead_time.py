def evaluate_lead_time_minutes(alert_times, onset_times):
    """Lead times for paired datetimes. An alert of None is a missed event."""
    leads = [(onset - alert).total_seconds() / 60 for alert, onset in zip(alert_times, onset_times) if alert]
    return {
        "events": len(onset_times), "missed": len(onset_times) - len(leads),
        "mean_lead_time_min": sum(leads) / len(leads) if leads else None,
        "min_lead_time_min": min(leads, default=None), "max_lead_time_min": max(leads, default=None),
    }
