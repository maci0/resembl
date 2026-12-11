; ---- 1001059B ----
?_1899:
    mov eax, 1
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
    nop
    nop
    nop
    nop
    nop
?_1900: push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+4H]
    cmp eax, 1
    jl ?_1913
    cmp eax, 3
    jg ?_1913
    mov eax, dword [esp+0CH]
    test eax, eax
    jnz ?_1904
    push eax
    push esi
    call ?_1891
    add esp, 8
    test eax, eax
    je ?_1913
    mov ecx, dword [esi+4H]
    mov eax, dword [esp+10H]
    cmp ecx, 1
    jnz ?_1901
    cmp al, 8
    jnc ?_1913
?_1901: cmp ecx, 2
    jnz ?_1902
    cmp al, 12
    jnc ?_1913
?_1902: cmp ecx, 3
    jnz ?_1903
    cmp al, 16
    jnc ?_1913
?_1903: mov ecx, dword [esi+8H]
    and eax, 0FFH
    pop esi
    lea eax, [eax+eax*4]
    lea eax, [ecx+eax*4]
    ret
?_1904: cmp eax, 1
    jnz ?_1908
    push eax
    push esi
    call ?_1891
    add esp, 8
    test eax, eax
    je ?_1913
    mov ecx, dword [esi+4H]
    mov eax, dword [esp+10H]
    cmp ecx, 1
    jnz ?_1905
    cmp al, 4
    jnc ?_1913
?_1905: cmp ecx, 2
    jnz ?_1906
    cmp al, 6
    jnc ?_1913
?_1906: cmp ecx, 3
    jnz ?_1907
    cmp al, 8
    jnc ?_1913
?_1907: and eax, 0FFH
    lea edx, [eax+eax*4]
    mov eax, dword [esi+0CH]
    pop esi
    lea eax, [eax+edx*4]
    ret
?_1908: cmp eax, 2
    jnz ?_1911
    push eax
    push esi
    call ?_1891
    add esp, 8
    test eax, eax
    jz ?_1913
    mov ecx, dword [esi+4H]
    cmp ecx, 1
    jz ?_1913
    mov eax, dword [esp+10H]
    cmp ecx, 2
    jnz ?_1909
    cmp al, 2
    jnc ?_1913
?_1909: cmp ecx, 3
    jnz ?_1910
    cmp al, 4
    jnc ?_1913
?_1910: mov edx, dword [esi+10H]
    and eax, 0FFH
    pop esi
    lea ecx, [eax+eax*4]
    lea eax, [edx+ecx*4]
    ret
?_1911: cmp eax, 3
    jnz ?_1913
    push eax
    push esi
    call ?_1891
    add esp, 8
    test eax, eax
    jz ?_1913
    mov eax, dword [esi+4H]
    cmp eax, 1
    jz ?_1913
    cmp eax, 2
    jz ?_1913
    cmp eax, 3
    mov eax, dword [esp+10H]
    jnz ?_1912
    cmp al, 2
    jnc ?_1913
?_1912: mov ecx, dword [esi+14H]
    and eax, 0FFH
    pop esi
    lea eax, [eax+eax*4]
    lea eax, [ecx+eax*4]
    ret
