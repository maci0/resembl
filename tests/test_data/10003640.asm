; ---- 10003640 ----
?_0267:
    mov eax, dword [?_5510]
    test eax, eax
    jnz ?_0268
    push 65584
    push ?_5109
    push ?_5108
    push 0
    call near [imp_MessageBoxA]
    ret
