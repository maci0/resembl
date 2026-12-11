; ---- 10021BB1 ----
?_4512:
    mov esi, dword [ebp+8H]
?_4513: mov al, byte [esi]
    or al, al
    jz ?_4514
    inc esi
    bt dword [esp], eax
    jnc ?_4513
    lea eax, [esi-1H]
?_4514: add esp, 32
    pop esi
    leave
    ret
