; ---- 100223BD ----
?_4612:
    mov edx, dword [esp+4H]
    push esi
    mov esi, dword [esp+0CH]
    xor eax, eax
    lea ecx, [edx+esi]
    cmp ecx, edx
    jc ?_4613
    cmp ecx, esi
    jnc ?_4614
?_4613: push 1
    pop eax
?_4614: mov edx, dword [esp+10H]
    pop esi
    mov dword [edx], ecx
    ret
