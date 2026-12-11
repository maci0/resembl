; ---- 1001549D ----
?_2364:
    cmp cl, 2
    jnz ?_2365
    mov eax, dword [esi+5DH]
    push 19
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    pop edi
    pop esi
    ret
