; ---- 10010260 ----
?_1861:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    mov dword [esi+27H], eax
    call ?_3297
    mov ecx, dword [esi+10H]
    mov dword [esi+2BH], eax
    lea eax, [esi+10H]
    cmp ecx, 6
    pop esi
    ja ?_1869
    jmp near [?_1870+ecx*4]
?_1862: push eax
    call ?_1970
    add esp, 4
    ret
?_1863: push eax
    call ?_1981
    add esp, 4
    ret
?_1864: push eax
    call ?_1992
    add esp, 4
    ret
?_1865: push eax
    call ?_2000
    add esp, 4
    ret
?_1866: push eax
    call ?_2008
    add esp, 4
    ret
?_1867: push eax
    call ?_2018
    add esp, 4
    ret
?_1868: push eax
    call ?_2025
    add esp, 4
    ret
