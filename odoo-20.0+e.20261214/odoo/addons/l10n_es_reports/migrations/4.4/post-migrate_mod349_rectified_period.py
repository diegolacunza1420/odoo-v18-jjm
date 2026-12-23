def migrate(cr, version):
    # The mod349 rectifications are now split per rectified period: apply the new groupby to the existing lines,
    # unless it was customized
    cr.execute("""
        UPDATE account_report_line
           SET user_groupby = groupby
         WHERE groupby = 'partner_id,rectified_period'
           AND user_groupby = 'partner_id'
    """)
