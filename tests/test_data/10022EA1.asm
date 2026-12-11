; ---- 10022EA1 ----
?_4768:
    mov eax, dword [esp+4H]
    push esi
    mov ecx, eax
    and eax, 1FH
    sar ecx, 5
    lea eax, [eax+eax*8]
    mov esi, 32768
    mov ecx, dword [?_5809+ecx*4]
    lea edx, [ecx+eax*4+4H]
    mov cl, byte [ecx+eax*4+4H]
    mov al, cl
    and eax, 80H
    cmp dword [esp+0CH], esi
    jnz ?_4769
    and cl, 7FH
    jmp ?_4770
?_4769: cmp dword [esp+0CH], 16384
    jnz ?_4771
    or cl, 0FFFFFF80H
?_4770: neg eax
    sbb eax, eax
    mov byte [edx], cl
    and ax, 0C000H
    add eax, esi
    pop esi
    ret
