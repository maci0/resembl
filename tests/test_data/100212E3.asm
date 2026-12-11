; ---- 100212E3 ----
?_4400:
    push ebx
    mov ebx, dword [esp+8H]
    xor eax, eax
    push ebp
    test bl, 01H
    push edi
    jz ?_4401
    push 16
    pop eax
?_4401: test bl, 04H
    jz ?_4402
    or al, 08H
?_4402: test bl, 08H
    jz ?_4403
    or al, 04H
?_4403: test bl, 10H
    jz ?_4404
    or al, 02H
?_4404: test bl, 20H
    jz ?_4405
    or al, 01H
?_4405: test bl, 02H
    jz ?_4406
    or eax, 80000H
?_4406: movzx ecx, bx
    push esi
    mov edx, ecx
    mov esi, 3072
    mov edi, 768
    and edx, esi
    mov ebp, 512
    jz ?_4409
    cmp edx, 1024
    jz ?_4408
    cmp edx, 2048
    jz ?_4407
    cmp edx, esi
    jnz ?_4409
    or eax, edi
    jmp ?_4409
?_4407: or eax, ebp
    jmp ?_4409
?_4408: or ah, 01H
?_4409: and ecx, edi
    pop esi
    jz ?_4410
    cmp ecx, ebp
    jnz ?_4411
    or eax, 10000H
    jmp ?_4411
?_4410: or eax, 20000H
?_4411: pop edi
    pop ebp
    test bh, 10H
    pop ebx
    jz ?_4412
    or eax, 40000H
?_4412: ret
