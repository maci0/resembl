; ---- 100154B7 ----
?_2365:
    cmp cl, 29
    jnz ?_2366
    mov ecx, dword [esi+5DH]
    push 253
    push 0
    push 1
    push ecx
    call ?_2482
    add esp, 16
    pop edi
    pop esi
    ret
