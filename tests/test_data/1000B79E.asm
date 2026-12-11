; ---- 1000B79E ----
?_1215:
    mov eax, dword [esi+1CCH]
    xor edx, edx
    and ah, 0FFFFFFF1H
    mov dword [esi+1CCH], eax
    mov cl, byte [?_5702+edi]
    cmp cl, 35
    jnz ?_1216
    or ah, 02H
    mov edx, 16384
    mov dword [esi+1CCH], eax
    jmp ?_1218
?_1216: cmp cl, 36
    jnz ?_1217
    or ah, 04H
    mov edx, 32768
    mov dword [esi+1CCH], eax
    jmp ?_1218
?_1217: cmp cl, 37
    jnz ?_1218
    or ah, 08H
    mov edx, 65536
    mov dword [esi+1CCH], eax
?_1218: not edx
    mov eax, ?_5654
?_1219: mov ebp, dword [eax]
    add eax, 540
    and ebp, edx
    cmp eax, ?_5662
    mov dword [eax-21CH], ebp
    jl ?_1219
    jmp ?_1208
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1220: mov ecx, 41
    mov eax, ?_5749
?_1221: cmp byte [eax], 38
    jz ?_1222
    sub eax, 24
    dec ecx
    cmp eax, ?_5702
    jnz ?_1221
    ret
