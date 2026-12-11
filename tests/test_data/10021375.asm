; ---- 10021375 ----
?_4413:
    push ebx
    mov ebx, dword [esp+8H]
    xor eax, eax
    push esi
    test bl, 10H
    jz ?_4414
    push 1
    pop eax
?_4414: test bl, 08H
    jz ?_4415
    or al, 04H
?_4415: test bl, 04H
    jz ?_4416
    or al, 08H
?_4416: test bl, 02H
    jz ?_4417
    or al, 10H
?_4417: test bl, 01H
    jz ?_4418
    or al, 20H
?_4418: test ebx, 80000H
    jz ?_4419
    or al, 02H
?_4419: mov ecx, ebx
    mov edx, 768
    and ecx, edx
    mov esi, 512
    jz ?_4422
    cmp ecx, 256
    jz ?_4421
    cmp ecx, esi
    jz ?_4420
    cmp ecx, edx
    jnz ?_4422
    or ah, 0CH
    jmp ?_4422
?_4420: or ah, 08H
    jmp ?_4422
?_4421: or ah, 04H
?_4422: mov ecx, ebx
    and ecx, 30000H
    jz ?_4423
    cmp ecx, 65536
    jnz ?_4424
    or eax, esi
    jmp ?_4424
?_4423: or eax, edx
?_4424: pop esi
    test ebx, 40000H
    pop ebx
    jz ?_4425
    or ah, 10H
?_4425: ret
