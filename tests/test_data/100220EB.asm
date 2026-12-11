; ---- 100220EB ----
?_4576:
    cmp dword [?_5818], 0
    jnz ?_4577
    push -3
    call ?_4527
    pop ecx
    mov dword [?_5818], 1
?_4577: ret
