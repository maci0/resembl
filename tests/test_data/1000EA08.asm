; ---- 1000EA08 ----
?_1639:
    mov al, byte [edi+14H]
    push ebx
    xor ebx, ebx
    lea edx, [edi+15H]
    test al, al
    jbe ?_1645
    push esi
?_1640: xor eax, eax
    mov al, byte [edx]
    inc edx
    fld dword [edx]
    lea ecx, [eax+eax*2+24H]
    mov eax, dword [esp+10H]
    shl ecx, 2
    add edx, 4
    fadd dword [ecx+eax]
    fstp dword [ecx+eax]
    mov esi, dword [esp+10H]
    fld dword [ecx+esi]
    fcomp qword [?_4909]
    fnstsw ax
    test ah, 01H
    jnz ?_1641
    fld dword [ecx+esi]
    fcomp qword [?_4908]
    fnstsw ax
    test ah, 01H
    jz ?_1643
?_1641: fld dword [ecx+esi]
    fcomp qword [?_4909]
    fnstsw ax
    test ah, 01H
    jz ?_1642
    fld qword [?_4909]
    jmp ?_1644
?_1642: fld dword [ecx+esi]
    jmp ?_1644
?_1643: fld qword [?_4908]
?_1644: fstp dword [ecx+esi]
    xor eax, eax
    inc ebx
    mov al, byte [edi+14H]
    cmp ebx, eax
    jc ?_1640
    pop esi
?_1645: mov eax, dword [esp+10H]
    pop ebx
    test eax, eax
    jz ?_1646
    mov byte [eax], 1
?_1646: xor eax, eax
    pop edi
    ret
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
