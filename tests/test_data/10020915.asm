; ---- 10020915 ----
?_4287:
    cmp dword [?_5618], 0
    jnz ?_4289
    push 11
    call ?_3610
    cmp dword [?_5618], 0
    pop ecx
    jnz ?_4288
    call ?_4290
    inc dword [?_5618]
?_4288: push 11
    call ?_3615
    pop ecx
?_4289: ret
